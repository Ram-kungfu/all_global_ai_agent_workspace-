"""
Multi-Agent Orchestrator: 3 sub-agents working together.
Flow: Researcher → Analyzer → Verifier → Final Answer.
"""
import logging
import asyncio
from typing import Dict, Any, List

from app.services.llm_client import chat_completion, LLMError
from app.services import knowledge_service

log = logging.getLogger(__name__)

async def run_multi_agent_debate(
    agent_id: str,
    user_question: str,
    personas: List[str] = None
) -> Dict[str, Any]:
    """
    Runs 3 AIs sequentially to get a verified answer.
    personas: Optional list to override default 3 roles.
    """
    if not personas:
        personas = [
            "You are the Researcher. Gather all relevant facts, data, and knowledge. Do not give final answer, just list facts.",
            "You are the Analyzer. Take the facts and build a clear, step-by-step answer.",
            "You are the Verifier. Review the answer strictly. Fix any mistakes, remove hallucinations. Give the final polished answer."
        ]

    # 1. RAG Search to give them context
    rag_context = await knowledge_service.search(agent_id, user_question)
    base_context = f"Context/Knowledge:\n{rag_context}\n\nQuestion: {user_question}"

    conversation_history = []
    
    # 2. Run each agent sequentially
    for i, role_prompt in enumerate(personas):
        sys_prompt = (
            f"{role_prompt}\n"
            f"You are part of a team solving a critical problem. "
            f"If previous agents gave output, review it and improve it."
        )
        
        messages = [{"role": "system", "content": sys_prompt}]
        
        # Add previous outputs to context
        if conversation_history:
            prev_outputs = "\n\n".join(
                [f"[{personas[j].split('.')[0]}] said:\n{conversation_history[j]}" for j in range(len(conversation_history))]
            )
            messages.append({"role": "user", "content": f"{base_context}\n\nPrevious Team Outputs:\n{prev_outputs}"})
        else:
            messages.append({"role": "user", "content": base_context})

        try:
            # Call LLM
            output = await chat_completion(messages)
            conversation_history.append(output)
            log.info(f"Multi-Agent Step {i+1} complete.")
        except LLMError as exc:
            log.error(f"Multi-Agent step {i+1} failed: {exc}")
            output = f"[Error in step {i+1}]"
            conversation_history.append(output)

    # Return the final answer (last step)
    return {
        "final_answer": conversation_history[-1],
        "steps": conversation_history,
        "status": "success"
    }

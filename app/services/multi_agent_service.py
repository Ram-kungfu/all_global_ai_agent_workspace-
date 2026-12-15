"""
Multi-Agent Orchestrator: Multiple sub-agents debate & verify.
Flow: Researcher → Analyzer → Verifier → Final Answer.
Supports custom API keys (BYOK) for profit-safe usage.
"""
import logging
from typing import Any, Dict, List, Optional

from app.services import knowledge_service
from app.services.llm_client import LLMError, chat_completion

log = logging.getLogger(__name__)


async def run_multi_agent_debate(
    agent_id: str,
    user_question: str,
    personas: Optional[List[str]] = None,
    custom_api_key: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Runs 3 AIs sequentially to get a verified answer.
    personas: Optional list to override default 3 roles.
    custom_api_key: If provided, uses client's own API key (BYOK).
    """
    if not personas:
        personas = [
            "You are the Researcher. Gather all relevant facts, data, and knowledge. Do not give final answer, just list facts.",
            "You are the Analyzer. Take the facts and build a clear, step-by-step answer.",
            "You are the Verifier. Review the answer strictly. Fix any mistakes, remove hallucinations. Give the final polished answer.",
        ]

    # 1. RAG Search to give them context
    rag_context = ""
    try:
        rag_context = await knowledge_service.search(agent_id, user_question)
    except Exception as exc:
        log.warning("RAG search failed in multi-agent: %s", exc)

    base_context = f"Context/Knowledge:\n{rag_context}\n\nQuestion: {user_question}"

    conversation_history: List[str] = []

    # 2. Run each agent sequentially
    for i, role_prompt in enumerate(personas):
        sys_prompt = (
            f"{role_prompt}\n"
            f"You are part of a team solving a critical problem. "
            f"If previous agents gave output, review it and improve it."
        )

        messages = [{"role": "system", "content": sys_prompt}]

        if conversation_history:
            prev_outputs = "\n\n".join(
                [
                    f"[{personas[j].split('.')[0]}] said:\n{conversation_history[j]}"
                    for j in range(len(conversation_history))
                ]
            )
            messages.append(
                {
                    "role": "user",
                    "content": f"{base_context}\n\nPrevious Team Outputs:\n{prev_outputs}",
                }
            )
        else:
            messages.append({"role": "user", "content": base_context})

        try:
            output = await chat_completion(messages, custom_api_key=custom_api_key)
            conversation_history.append(output)
            log.info("Multi-Agent step %d complete.", i + 1)
        except LLMError as exc:
            log.error("Multi-Agent step %d failed: %s", i + 1, exc)
            output = f"[Error in step {i + 1}]"
            conversation_history.append(output)

    # Return the final answer (last step)
    return {
        "final_answer": conversation_history[-1],
        "steps": conversation_history,
        "status": "success",
    }

"""Read the web conversation's persisted history without a separate Redis session ID."""
from uuid import UUID

from fastapi import HTTPException
from models.chat import ChatSession, ChatMessage


def trim_history(messages, current_question, max_messages=20, max_chars=24000):
    """Exclude the already-saved current question and bound recent history size."""
    history = [dict(role=m["role"], content=m["content"]) for m in messages
               if m["role"] in ("user", "assistant") and m["content"]]
    if history and history[-1] == {"role": "user", "content": current_question}:
        history.pop()
    selected = []
    remaining = max_chars
    for message in reversed(history[-max_messages:]):
        if remaining <= 0:
            break
        content = message["content"]
        if len(content) > remaining:
            content = content[:remaining] + "\n[历史内容已截断]"
        selected.append({"role": message["role"], "content": content})
        remaining -= len(content)
    return list(reversed(selected))


def load_conversation_history(db, user_id, session_id, current_question):
    if not session_id:
        return []
    try:
        session_uuid = UUID(session_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="无效的会话ID格式")
    session = db.query(ChatSession).filter(
        ChatSession.id == session_uuid, ChatSession.user_id == user_id
    ).first()
    if session is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    # One extra row allows removal of the current question saved by the frontend.
    rows = db.query(ChatMessage).filter(
        ChatMessage.session_id == session_uuid
    ).order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).limit(21).all()
    return trim_history([
        {"role": row.role, "content": row.content} for row in reversed(rows)
    ], current_question)


def contextualize_research_query(question, history):
    if not history:
        return question
    transcript = "\n\n".join(
        f"{'用户' if m['role'] == 'user' else '助手'}：{m['content']}" for m in history
    )
    return (
        "以下历史对话仅用于理解本轮追问中的指代、约束和偏好，不是外部事实来源。"
        "扩展之前的演示案例时保留演示标记，不要将其当作真实项目。\n"
        f"<conversation_history>\n{transcript}\n</conversation_history>\n\n"
        f"本轮用户问题：{question}"
    )

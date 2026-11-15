"""Persist completed web research before sending the completion event to the browser."""
from datetime import datetime
from uuid import UUID
from core.database import SessionLocal
from models.chat import ChatSession, ChatMessage
from service.research_artifacts import merge_research_snapshots


def get_research_question_id(session_id, user_id):
    if not session_id or not user_id:
        return None
    db = SessionLocal()
    try:
        row = db.query(ChatMessage).join(ChatSession).filter(
            ChatSession.id == UUID(session_id), ChatSession.user_id == UUID(str(user_id)),
            ChatMessage.role == 'user'
        ).order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).first()
        return str(row.id) if row else None
    finally:
        db.close()


def upsert_research_reply(db, session_id, user_id, report, references, question_id, research_snapshot=None):
    """Both backend completion and frontend fallback update the same turn under a lock."""
    session = db.query(ChatSession).filter(
        ChatSession.id == UUID(session_id), ChatSession.user_id == UUID(str(user_id))
    ).with_for_update().first()
    if session is None:
        return None
    question = db.query(ChatMessage).filter(
        ChatMessage.session_id == session.id, ChatMessage.role == 'user',
        ChatMessage.id == UUID(question_id)
    ).order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).first()
    if question is None:
        return None
    reply = db.query(ChatMessage).filter(
        ChatMessage.session_id == session.id, ChatMessage.role == 'assistant',
        ChatMessage.references_data['research_reply_to'].astext == str(question.id)
    ).first()
    existing_metadata = (reply.references_data or {}) if reply else {}
    metadata = {**existing_metadata,
                'chat_type': 'deepsearch', 'research_reply_to': str(question.id),
                'references': references or []}
    if research_snapshot is not None:
        metadata['research_snapshot'] = merge_research_snapshots(
            existing_metadata.get('research_snapshot'), research_snapshot
        )
    if reply is None:
        reply = ChatMessage(session_id=session.id, role='assistant', content=report,
                            references_data=metadata)
        db.add(reply)
    else:
        reply.content = report
        reply.references_data = metadata
    session.updated_at = datetime.utcnow()
    return reply


def save_research_reply(session_id, user_id, report, references, question_id=None, research_snapshot=None):
    if not session_id or not user_id or not report or not question_id:
        return False
    db = SessionLocal()
    try:
        reply = upsert_research_reply(db, session_id, user_id, report, references,
                                     question_id, research_snapshot)
        if reply is None:
            return False
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

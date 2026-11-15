"""Persistent Milvus collection bindings and conservative recovery of legacy uploads."""
import hashlib
import logging
import re
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from models.knowledge import KnowledgeBase, Document
from service.milvus_service import get_milvus_service

logger = logging.getLogger(__name__)
STABLE_NAME = re.compile(r'^kb_[0-9a-f]{32}$')


def collection_for_kb(kb_id):
    return f'kb_{UUID(str(kb_id)).hex}'


def legacy_collection_name(name):
    return f'kb_{name}'.lower().replace(' ', '_')


def resolve_knowledge_collection(db, kb, documents, milvus=None):
    try:
        return _resolve_knowledge_collection(db, kb, documents, milvus)
    except HTTPException:
        raise
    except Exception:
        logger.exception('Could not resolve knowledge base storage for %s', kb.id)
        raise HTTPException(503, '知识库切片读取失败，请检查 Milvus 服务连接后重试')


def _resolve_knowledge_collection(db, kb, documents, milvus=None):
    """Persist the physical collection once; subsequent renames only change display text.

    Legacy rows contain filename hashes, not PostgreSQL IDs. Recovery rejects
    ambiguous filenames/collections instead of guessing which user's data to read.
    No vectors are moved, deleted, or regenerated.
    """
    if kb.vector_collection:
        return kb.vector_collection
    stable = collection_for_kb(kb.id)

    def bind(collection):
        kb.vector_collection = collection
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            db.refresh(kb)
            if kb.vector_collection == collection:
                return collection
            raise HTTPException(409, '该向量集合已关联其他知识库，请联系管理员核对')
        logger.info('Bound knowledge base %s to collection %s', kb.id, collection)
        return collection

    if not documents:
        return bind(stable)
    storage = milvus if milvus is not None else get_milvus_service()
    if storage.collection_exists(stable):
        return bind(stable)

    other_kbs = db.query(KnowledgeBase).filter(KnowledgeBase.id != kb.id).all()
    claimed = {other.vector_collection for other in other_kbs if other.vector_collection}
    current = legacy_collection_name(kb.name)
    collections = storage.list_collections()

    def matches(collection):
        if collection in claimed:
            return False
        for doc in documents:
            doc_hash = hashlib.md5(doc.filename.encode()).hexdigest()
            rows = storage.get_scoped_chunks(collection, [doc_hash], limit=1)
            if not any(r.get('doc_id') == doc_hash and r.get('filename') == doc.filename for r in rows):
                return False
        return True

    candidates = []
    if current in collections and not STABLE_NAME.fullmatch(current):
        if any(not other.vector_collection and legacy_collection_name(other.name) == current for other in other_kbs):
            raise HTTPException(409, '旧知识库集合名称冲突，无法安全确定切片归属，请联系管理员核对')
        if matches(current):
            candidates = [current]
    if not candidates:
        # After a legacy KB was renamed, filenames are the remaining association.
        # Do not infer ownership if another KB contains the same filename.
        shared_file = db.query(Document.id).filter(
            Document.knowledge_base_id != kb.id,
            Document.filename.in_([doc.filename for doc in documents]),
        ).first()
        if shared_file:
            raise HTTPException(409, '旧知识库改名后存在同名文档，无法安全自动关联，请联系管理员核对原集合')
        candidates = [name for name in collections
                      if name.startswith('kb_') and not STABLE_NAME.fullmatch(name) and matches(name)]
    if len(candidates) != 1:
        detail = ('找到了多个可能的旧向量集合，无法安全自动关联，请联系管理员核对'
                  if candidates else '文档记录存在，但未找到对应的向量切片，请检查原 Milvus 数据卷与集合')
        raise HTTPException(409, detail)

    return bind(candidates[0])

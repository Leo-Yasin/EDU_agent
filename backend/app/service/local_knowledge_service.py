"""Scoped document QA retrieval over the collections populated by web uploads."""
import hashlib
import logging
import math
import re
from collections import Counter
from fastapi import HTTPException
from models.knowledge import KnowledgeBase, Document
from service.embedding_service import generate_embedding
from service.milvus_service import get_milvus_service

logger = logging.getLogger(__name__)


def collection_for_name(name):
    return f'kb_{name}'.lower().replace(' ', '_')


def query_terms(question):
    cleaned = re.sub(r'请问|请你|请|有哪些|哪些|所有|全部|多少|什么|如何|其中|书中|教材中|帮我|列出|一下|的|了|吗|呢', ' ', question)
    terms = set(re.findall(r'[a-zA-Z0-9]{2,}', cleaned.lower()))
    for span in re.findall(r'[\u4e00-\u9fff]+', cleaned):
        for size in (2, 3, 4):
            terms.update(span[i:i + size] for i in range(len(span) - size + 1))
    # Textbook poems also occur outside the main poetry lessons.
    if re.search(r'古诗|诗词|诗歌', question):
        terms.update(('古诗', '诗词', '日积月累', '目录'))
    elif re.search(r'哪些|所有|全部|清单|列出', question):
        terms.add('目录')
    return terms


def select_chunks(question, rows, semantic_ids=(), max_chunks=60, max_chars=32000):
    """Combine vector hits with literal headings and adjacent chunks for list questions."""
    terms = query_terms(question)
    frequency = Counter(term for row in rows for term in terms if term in row['content'].lower())
    anchors = {'古诗', '诗词', '日积月累', '目录'} if re.search(r'古诗|诗词|诗歌', question) else {'目录'}
    def score(row):
        text = row['content'].lower()
        return sum((5 if term in anchors else 1) * math.log(1 + len(rows) / frequency[term])
                   for term in terms if term in text)
    by_id = {row['id']: row for row in rows}
    literal = sorted((row for row in rows if score(row) > 0), key=score, reverse=True)[:20]
    seeds = list(dict.fromkeys([*semantic_ids[:12], *(row['id'] for row in literal)]))
    selected = {}
    def add(row):
        if row and len(selected) < max_chunks:
            selected.setdefault(row['id'], row)
    for key in seeds:
        add(by_id.get(key))
    positions = {(r['_collection'], r['doc_id'], r['chunk_index']): r for r in rows}
    for key in seeds:
        row = by_id.get(key)
        if row:
            for offset in (-1, 1, 2):
                add(positions.get((row['_collection'], row['doc_id'], row['chunk_index'] + offset)))
    result = []
    remaining = max_chars
    for row in sorted(selected.values(), key=lambda r: (r['_collection'], r['filename'], r['chunk_index'])):
        if len(row['content']) > remaining:
            continue
        remaining -= len(row['content'])
        result.append(row)
    return result


class LocalKnowledgeService:
    def __init__(self, db):
        self.db = db

    def resolve_scope(self, user_id, knowledge_base_ids=()):
        owned = self.db.query(KnowledgeBase).filter(KnowledgeBase.user_id == user_id).all()
        requested = {str(value) for value in knowledge_base_ids}
        if requested - {str(kb.id) for kb in owned}:
            raise HTTPException(404, '所选知识库不存在或无权访问')
        selected = [kb for kb in owned if not requested or str(kb.id) in requested]
        if not selected:
            return []
        # Legacy uploads use names as collection IDs. Do not read a shared ambiguous name.
        all_names = self.db.query(KnowledgeBase.id, KnowledgeBase.name).all()
        for kb in selected:
            if any(str(other.id) != str(kb.id) and collection_for_name(other.name) == collection_for_name(kb.name)
                   for other in all_names):
                raise HTTPException(409, '旧知识库的集合名称存在冲突，请使用唯一名称重新导入文档后检索')
        documents = self.db.query(Document).filter(
            Document.knowledge_base_id.in_([kb.id for kb in selected]),
            Document.user_id == user_id, Document.status == 'completed',
        ).all()
        scopes = []
        for kb in selected:
            docs = [doc for doc in documents if doc.knowledge_base_id == kb.id]
            if docs:
                scopes.append((kb, docs))
        return scopes

    def research_scope(self, user_id, knowledge_base_ids=()):
        return [{
            'collection': collection_for_name(kb.name),
            'doc_ids': [hashlib.md5(doc.filename.encode()).hexdigest() for doc in docs],
            'filenames': [doc.filename for doc in docs],
        } for kb, docs in self.resolve_scope(user_id, knowledge_base_ids)]

    def retrieve(self, question, user_id, knowledge_base_ids=(), history=()):
        scopes = self.resolve_scope(user_id, knowledge_base_ids)
        if not scopes:
            return []
        retrieval_query = question
        if re.search(r'这|它|上面|刚才|继续|第.{0,2}首|作者是谁', question) and history:
            retrieval_query = '\n'.join(m['content'][:600] for m in history[-2:]) + '\n' + question
        milvus = get_milvus_service()
        rows, vectors = [], []
        for kb, documents in scopes:
            collection = collection_for_name(kb.name)
            # Current uploader stores MD5(filename), not the PostgreSQL document UUID.
            allowed = {hashlib.md5(doc.filename.encode()).hexdigest(): doc for doc in documents}
            chunks = milvus.get_scoped_chunks(collection, list(allowed), limit=2048)
            for chunk in chunks:
                document = allowed.get(chunk['doc_id'])
                if document and chunk['filename'] == document.filename:
                    rows.append({**chunk, '_collection': collection, '_kb': kb, '_document': document})
            vectors.append((collection, list(allowed)))
        if not rows:
            return []
        semantic_ids = []
        try:
            vector = generate_embedding(retrieval_query)
            if vector:
                hits = []
                for collection, document_ids in vectors:
                    hits.extend(milvus.search(collection, vector, top_k=16, doc_ids=document_ids))
                semantic_ids = [hit['id'] for hit in sorted(hits, key=lambda h: h.get('score', 0), reverse=True)]
        except Exception:
            logger.warning('Vector retrieval unavailable; using scoped literal retrieval', exc_info=True)
        chosen = select_chunks(retrieval_query, rows, semantic_ids)
        references = []
        for i, row in enumerate(chosen, 1):
            kb, doc = row['_kb'], row['_document']
            position = int(row['chunk_index']) + 1
            references.append({
                'id': i, 'source': 'knowledge', 'title': f'{doc.filename} · 切片 {position}',
                'content': row['content'],
                'content_with_weight': f'知识库：{kb.name}；文档：{doc.filename}；切片编号：{position}\n{row["content"]}',
                'link': f'/knowledge?kb_id={kb.id}&doc_id={doc.id}&chunk_index={row["chunk_index"]}',
                'document_id': str(doc.id), 'kb_id': str(kb.id), 'chunk_index': row['chunk_index'],
            })
        return references

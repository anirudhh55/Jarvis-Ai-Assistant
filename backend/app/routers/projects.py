from io import BytesIO
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, StringConstraints
from pypdf import PdfReader
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from typing import Annotated

from ..deps import get_current_user, get_db
from ..models import Project, ProjectDocument, User
from ..security import rate_limiter

router = APIRouter(prefix="/api/v1/projects", tags=["projects"])
MAX_PDF_BYTES = 5 * 1024 * 1024
MAX_PAGES = 60
WORD = re.compile(r"[^\W_]{3,}")
STOP_WORDS = set("the and for with that this from what where how can you please tell about find look pdf document page pages explain help which were are was has have does".split())


class ProjectInput(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    context: str = Field(default="", max_length=4000)


def owned_project(db: Session, user_id: str, project_id: str) -> Project:
    project = db.scalar(select(Project).where(Project.id == project_id, Project.user_id == user_id))
    if not project:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project


def project_data(project: Project) -> dict:
    return {"id": project.id, "name": project.name, "context": project.context}


def doc_data(document: ProjectDocument) -> dict:
    return {"id": document.id, "name": document.name, "page_count": len(document.pages)}


@router.get("")
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [project_data(row) for row in db.scalars(select(Project).where(Project.user_id == user.id).order_by(Project.name))]


@router.post("", status_code=201)
def create_project(payload: ProjectInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    count = db.scalar(select(func.count()).select_from(Project).where(Project.user_id == user.id))
    if count >= 30:
        raise HTTPException(status_code=409, detail="You have reached the limit of 30 projects.")
    project = Project(user_id=user.id, **payload.model_dump())
    db.add(project)
    db.commit()
    return project_data(project)


@router.put("/{project_id}")
def update_project(project_id: str, payload: ProjectInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = owned_project(db, user.id, project_id)
    project.name = payload.name
    project.context = payload.context
    db.commit()
    return project_data(project)


@router.delete("/{project_id}", status_code=204)
def remove_project(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(owned_project(db, user.id, project_id))
    db.commit()


@router.get("/{project_id}/documents")
def list_documents(project_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owned_project(db, user.id, project_id)
    return [doc_data(doc) for doc in db.scalars(select(ProjectDocument).where(ProjectDocument.project_id == project_id).order_by(ProjectDocument.name))]


def extract_pages(data: bytearray) -> list[str]:
    try:
        pdf = PdfReader(BytesIO(data))
        if pdf.is_encrypted or len(pdf.pages) > MAX_PAGES:
            raise HTTPException(status_code=422, detail="Upload an unlocked PDF with at most 60 pages.")
        pages = []
        for page in pdf.pages:
            pages.append((page.extract_text() or "").strip()[:16000])
        if not any(pages):
            raise HTTPException(status_code=422, detail="This PDF has no selectable text. Upload a PDF with a text layer.")
        return pages
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=422, detail="Could not read this PDF.") from exc


@router.post("/{project_id}/documents", status_code=201)
async def upload_document(project_id: str, request: Request, filename: str = Query(min_length=1, max_length=160),
                          user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owned_project(db, user.id, project_id)
    rate_limiter.check(f"project-upload:{user.id}", 8)
    count = db.scalar(select(func.count()).select_from(ProjectDocument).where(ProjectDocument.project_id == project_id))
    if count >= 12:
        raise HTTPException(status_code=409, detail="This project already has 12 PDFs.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_PDF_BYTES:
            raise HTTPException(status_code=413, detail="The PDF must be 5 MB or smaller.")
        data.extend(chunk)
    if not data.startswith(b"%PDF-"):
        raise HTTPException(status_code=415, detail="Upload a PDF file.")
    pages = await run_in_threadpool(extract_pages, data)
    document = ProjectDocument(project_id=project_id, name=filename, pages=pages)
    db.add(document)
    db.commit()
    return doc_data(document)


@router.delete("/{project_id}/documents/{document_id}", status_code=204)
def remove_document(project_id: str, document_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owned_project(db, user.id, project_id)
    db.execute(delete(ProjectDocument).where(ProjectDocument.project_id == project_id, ProjectDocument.id == document_id))
    db.commit()


@router.get("/{project_id}/documents/{document_id}/pages/{page}")
def document_page(project_id: str, document_id: str, page: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owned_project(db, user.id, project_id)
    doc = db.scalar(select(ProjectDocument).where(ProjectDocument.project_id == project_id, ProjectDocument.id == document_id))
    if not doc or not 1 <= page <= len(doc.pages):
        raise HTTPException(status_code=404, detail="Document page not found.")
    return {**doc_data(doc), "page": page, "text": doc.pages[page - 1]}


@router.get("/{project_id}/context")
def project_context(project_id: str, query: str = Query(max_length=2000), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = owned_project(db, user.id, project_id)
    rate_limiter.check(f"project-context:{user.id}", 40)
    words = set(WORD.findall(query.casefold())) - STOP_WORDS
    documents = db.scalars(select(ProjectDocument).where(ProjectDocument.project_id == project_id)).all()
    ranked = []
    for doc in documents:
        for page, text in enumerate(doc.pages, start=1):
            matches = [match for match in WORD.finditer(text) if match.group().casefold() in words]
            if not text:
                continue
            origin = max(0, matches[0].start() - 200) if matches else 0
            score = len({match.group().casefold() for match in matches}) * 4 + min(12, len(matches))
            ranked.append((score, {"name": doc.name, "document_id": doc.id, "page": page, "text": text[origin:origin + 1800]}))
    ranked.sort(key=lambda item: item[0], reverse=True)
    matching = [item for score, item in ranked if score > 0]
    return {"project": project_data(project), "excerpts": (matching or [item for _, item in ranked[:3]])[:6]}

"""Lyrics Studio: documents and optional local-LLM generation."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from .. import lyrics_llm
from ..db import get_db
from ..models import LyricsDocument
from ..schemas import LyricsCreate, LyricsGenerateRequest, LyricsOut, LyricsUpdate
from ..security import check_local_origin, require_id, safe_filename
from ..settings_store import get_setting

router = APIRouter(prefix="/api/lyrics", tags=["lyrics"])

SECTION_RE = re.compile(r"^\[[A-Za-z0-9 '#-]+\]$")


def _to_out(document: LyricsDocument) -> LyricsOut:
    return LyricsOut(
        id=document.id,
        title=document.title,
        body=document.body,
        language=document.language,
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


@router.get("", response_model=list[LyricsOut])
def list_documents(db: Session = Depends(get_db), search: str = "") -> list[LyricsOut]:
    query = db.query(LyricsDocument)
    if search:
        pattern = f"%{search}%"
        query = query.filter(
            LyricsDocument.title.ilike(pattern) | LyricsDocument.body.ilike(pattern)
        )
    rows = query.order_by(LyricsDocument.updated_at.desc()).all()
    return [_to_out(row) for row in rows]


@router.post("", response_model=LyricsOut, status_code=status.HTTP_201_CREATED)
def create_document(
    payload: LyricsCreate,
    request: Request,
    db: Session = Depends(get_db),
) -> LyricsOut:
    check_local_origin(request)
    document = LyricsDocument(
        title=payload.title.strip() or "Untitled lyrics",
        body=payload.body,
        language=payload.language,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    return _to_out(document)


@router.get("/llm/status")
def llm_status(db: Session = Depends(get_db)) -> dict:
    model = str(get_setting(db, "llm_model", "") or "")
    threads = int(get_setting(db, "llm_threads", 0) or 0)
    return lyrics_llm.status(model, threads)


@router.post("/generate", response_model=dict)
def generate_lyrics(
    payload: LyricsGenerateRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    check_local_origin(request)
    model = str(get_setting(db, "llm_model", "") or "")
    threads = int(get_setting(db, "llm_threads", 0) or 0)
    state = lyrics_llm.status(model, threads)
    if not state["ready"]:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, state["message"])

    try:
        text = lyrics_llm.generate(
            topic=payload.topic,
            language=payload.language,
            genres=payload.genres,
            moods=payload.moods,
            structure=payload.structure,
            explicit=payload.explicit,
            max_tokens=payload.max_tokens,
            model_path=model,
            threads=threads,
        )
    except RuntimeError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR, f"Lyric generation failed: {exc}"
        ) from exc

    if not text.strip():
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "The local model returned no lyrics. Try a longer topic or a different model.",
        )
    return {"lyrics": text, "title": payload.topic[:80], "model": Path(model).name}


@router.get("/sections")
def sections() -> dict:
    return {
        "tags": [
            "[Intro]",
            "[Verse 1]",
            "[Pre-Chorus]",
            "[Chorus]",
            "[Verse 2]",
            "[Bridge]",
            "[Final Chorus]",
            "[Outro]",
        ],
        "structures": lyrics_llm.STRUCTURES,
    }


@router.get("/{document_id}", response_model=LyricsOut)
def get_document(document_id: str, db: Session = Depends(get_db)) -> LyricsOut:
    document = db.get(LyricsDocument, require_id(document_id, "lyrics"))
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lyrics not found.")
    return _to_out(document)


@router.patch("/{document_id}", response_model=LyricsOut)
def update_document(
    document_id: str,
    payload: LyricsUpdate,
    request: Request,
    db: Session = Depends(get_db),
) -> LyricsOut:
    check_local_origin(request)
    document = db.get(LyricsDocument, require_id(document_id, "lyrics"))
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lyrics not found.")
    if payload.title is not None:
        document.title = payload.title.strip() or document.title
    if payload.body is not None:
        document.body = payload.body
    if payload.language is not None:
        document.language = payload.language
    db.commit()
    db.refresh(document)
    return _to_out(document)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
def delete_document(
    document_id: str,
    request: Request,
    db: Session = Depends(get_db),
):
    check_local_origin(request)
    document = db.get(LyricsDocument, require_id(document_id, "lyrics"))
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lyrics not found.")
    db.delete(document)
    db.commit()


@router.get("/{document_id}/export")
def export_document(document_id: str, db: Session = Depends(get_db)) -> Response:
    document = db.get(LyricsDocument, require_id(document_id, "lyrics"))
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lyrics not found.")
    filename = f"{safe_filename(document.title, 'lyrics')}.txt"
    body = f"{document.title}\n\n{document.body}\n"
    return Response(
        content=body,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

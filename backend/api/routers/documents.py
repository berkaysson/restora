from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from application.use_cases.get_document import GetDocumentUseCase
from application.use_cases.list_documents import ListDocumentsUseCase
from application.use_cases.get_document_edits import GetDocumentEditsUseCase
from application.use_cases.save_document_edits import SaveDocumentEditsUseCase
from application.dto.document_dto import DocumentDTO, PageDTO
from application.dto.edits_dto import DocumentEditsDTO
from domain.exceptions.business_exceptions import DocumentNotFoundException
from api.dependencies import (
    get_get_document_edits_use_case,
    get_get_document_use_case,
    get_list_documents_use_case,
    get_save_document_edits_use_case,
)

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.get("", response_model=List[DocumentDTO])
async def list_documents(
    use_case: ListDocumentsUseCase = Depends(get_list_documents_use_case),
):
    """
    Tüm dokümanları listeler.
    """
    return await use_case.execute()


@router.get("/{job_id}", response_model=DocumentDTO)
async def get_document(
    job_id: str, use_case: GetDocumentUseCase = Depends(get_get_document_use_case)
):
    """
    Belirli bir dokümanın detaylarını ve durumunu getirir.
    """
    doc = await use_case.execute(job_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Doküman bulunamadı")
    return doc


@router.get("/{job_id}/pages", response_model=List[PageDTO])
async def list_pages(
    job_id: str, use_case: GetDocumentUseCase = Depends(get_get_document_use_case)
):
    """
    Bir dokümana ait sayfaları listeler.
    """
    doc = await use_case.execute(job_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Doküman bulunamadı")
    return doc.pages


@router.get("/{job_id}/pages/{page_number}", response_model=PageDTO)
async def get_page(
    job_id: str,
    page_number: int,
    use_case: GetDocumentUseCase = Depends(get_get_document_use_case),
):
    """
    Belirli bir sayfanın OCR verilerini ve detaylarını getirir.
    """
    doc = await use_case.execute(job_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Doküman bulunamadı")

    page = next((p for p in doc.pages if p.page_number == page_number), None)
    if not page:
        raise HTTPException(status_code=404, detail="Sayfa bulunamadı")

    return page


@router.get("/{job_id}/edits", response_model=DocumentEditsDTO)
async def get_edits(
    job_id: str,
    use_case: GetDocumentEditsUseCase = Depends(get_get_document_edits_use_case),
):
    """
    Kullanıcının dokümanda kaydettiği düzenlemeleri getirir (yoksa boş).
    """
    try:
        return await use_case.execute(job_id)
    except DocumentNotFoundException as e:
        raise HTTPException(status_code=404, detail="Doküman bulunamadı") from e


@router.put("/{job_id}/edits", status_code=status.HTTP_204_NO_CONTENT)
async def save_edits(
    job_id: str,
    edits: DocumentEditsDTO,
    use_case: SaveDocumentEditsUseCase = Depends(get_save_document_edits_use_case),
) -> None:
    """
    Dokümanın düzenlemelerini gönderilenlerle değiştirir; OCR sonucuna dokunmaz.
    """
    try:
        await use_case.execute(job_id, edits)
    except DocumentNotFoundException as e:
        raise HTTPException(status_code=404, detail="Doküman bulunamadı") from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

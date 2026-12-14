import os
from dataclasses import dataclass
from domain.interfaces import IDocumentRepository, ILogger, ITaskQueue
from domain.value_objects.document_status import DocumentStatus


@dataclass
class RecoveryReport:
    requeued: int = 0
    failed: int = 0


class RecoverUnfinishedPagesUseCase:
    """
    Uygulama kapanırken yarım kalan sayfaları açılışta yeniden kuyruğa alır (E8).

    Kuyruk yalnızca bellekte olduğu için kapanışta bekleyen işler kaybolur; DB'de
    ise bu sayfalar PENDING ya da PROCESSING olarak kalır. Bu use case:
      - PROCESSING sayfaları PENDING'e çeker (işleme yarıda kesilmişti),
      - kaynak dosyası hâlâ duran sayfaları belge ve sayfa sırasıyla kuyruğa ekler,
      - kaynak dosyası silinmiş sayfaları FAILED olarak işaretler.
    FAILED sayfalara dokunmaz; onları kullanıcı "yeniden işle" ile başlatır.
    Kuyruk başlatılmadan önce ya da sonra çağrılabilir.
    """

    def __init__(
        self,
        repository: IDocumentRepository,
        task_queue: ITaskQueue,
        *,
        logger: ILogger,
    ):
        self.repository = repository
        self.task_queue = task_queue
        self.logger = logger

    async def execute(self) -> RecoveryReport:
        report = RecoveryReport()
        jobs_with_missing_file = set()

        for page, file_path in self.repository.list_unfinished_pages():
            if not file_path or not os.path.exists(file_path):
                page.mark_as_failed("Kaynak dosya bulunamadı; sayfa yeniden kuyruğa alınamadı.")
                self.repository.save_page(page)
                jobs_with_missing_file.add(page.document_id)
                report.failed += 1
                continue

            if page.status == DocumentStatus.PROCESSING:
                page.status = DocumentStatus.PENDING
                self.repository.save_page(page)

            await self.task_queue.enqueue_page(page.document_id, page.page_number, file_path)
            report.requeued += 1

        for job_id in sorted(jobs_with_missing_file):
            await self.logger.log(
                f"Recovery: Source file of job {job_id} is missing; its unfinished pages were marked failed.",
                "backend",
            )

        if report.requeued or report.failed:
            await self.logger.log(
                f"Recovery: {report.requeued} unfinished page(s) re-queued, {report.failed} marked failed.",
                "backend",
            )
        return report

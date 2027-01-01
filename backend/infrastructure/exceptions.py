class InfrastructureException(Exception):
    """Infrastructure katmanındaki genel hatalar için temel sınıf."""
    pass

class OCREngineException(InfrastructureException):
    """OCR motoru işlemleri sırasında oluşan hatalar."""

    #: Kurulum sırasında kullanıcıya gösterilecek neden (OcrEngineError)
    reason = "other"

class QueueException(InfrastructureException):
    """Kuyruk işlemleri sırasında oluşan hatalar."""
    pass

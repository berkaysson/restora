class InfrastructureException(Exception):
    """Infrastructure katmanındaki genel hatalar için temel sınıf."""
    pass

class OCREngineException(InfrastructureException):
    """OCR motoru işlemleri sırasında oluşan hatalar."""
    pass

class QueueException(InfrastructureException):
    """Kuyruk işlemleri sırasında oluşan hatalar."""
    pass

class RestoraException(Exception):
    """Tüm domain hataları için temel sınıf."""
    pass

class DocumentNotFoundException(RestoraException):
    """İstenen doküman bulunamadığında fırlatılır."""
    def __init__(self, job_id: str):
        self.message = f"Document with ID {job_id} not found."
        super().__init__(self.message)


class UnknownEngineException(RestoraException):
    """There is no OCR engine with this name."""


class EngineBusyException(RestoraException):
    """The OCR engine cannot be changed now: it is reading or being removed."""


class InvalidPageSelectionException(RestoraException):
    """The requested pages cannot be read or are not in the document."""


class UnreadableDocumentException(RestoraException):
    """The file cannot be opened as the document its extension promises."""

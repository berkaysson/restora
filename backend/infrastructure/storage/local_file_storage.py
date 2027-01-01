import json
import os
import shutil
import uuid
from pathlib import Path

from PIL import Image

from domain.interfaces import IFileStorage
from infrastructure.exceptions import InfrastructureException


class LocalFileStorage(IFileStorage):
    """Yerel dosya sistemini kullanarak IFileStorage arayüzünü uygular.

    Klasör yapısı eski storage_manager.py ile birebir uyumludur:
        uploads/
        └── {job_id}/
            ├── {filename}            ← Yüklenen orijinal dosya
            └── pages/
                ├── page_001.png      ← Çıkartılan sayfa resimleri
                └── page_001_ocr.json ← OCR sonuçları
    """

    def __init__(self, base_dir: str = "uploads"):
        self.base_dir = Path(base_dir)
        self._ensure_base_dir()

    def _ensure_base_dir(self):
        try:
            self.base_dir.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            raise InfrastructureException(f"Base directory creation failed: {e}") from e

    # ------------------------------------------------------------------
    # IFileStorage zorunlu metodları
    # ------------------------------------------------------------------

    def save_file(self, job_id: str, filename: str, content: bytes) -> str:
        """Dosyayı job klasörüne kaydeder; pages/ alt klasörünü de garantiye alır."""
        job_dir = self.base_dir / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        # pages/ alt klasörünü hemen oluştur — OCR işleminde hazır olsun
        (job_dir / "pages").mkdir(exist_ok=True)

        file_path = job_dir / filename
        try:
            with open(file_path, "wb") as f:
                f.write(content)
            return str(file_path)
        except Exception as e:
            raise InfrastructureException(f"File save failed: {e}") from e

    def save_json(self, job_id: str, filename: str, data: dict) -> str:
        """JSON verisini kaydeder.
        
        filename alt klasör içerebilir (örn. 'pages/page_001_ocr.json').
        Gerekli klasörler otomatik oluşturulur.
        """
        file_path = self.base_dir / job_id / filename
        try:
            # Alt klasörleri (örn. pages/) otomatik oluştur
            file_path.parent.mkdir(parents=True, exist_ok=True)
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
            return str(file_path)
        except Exception as e:
            raise InfrastructureException(f"JSON save failed: {e}") from e

    def delete_job_directory(self, job_id: str) -> None:
        """Job klasörünü ve içindeki tüm dosyaları siler."""
        job_dir = self.base_dir / job_id
        if job_dir.exists() and job_dir.is_dir():
            try:
                shutil.rmtree(job_dir)
            except Exception as e:
                raise InfrastructureException(f"Directory deletion failed: {e}") from e

    # ------------------------------------------------------------------
    # Yardımcı metodlar (eski storage_manager API'si ile uyumlu)
    # ------------------------------------------------------------------

    def get_page_image_path(self, job_id: str, page_number: int) -> str:
        """Sayfa resminin kalıcı yolunu döner: uploads/{job_id}/pages/page_001.png"""
        return str(self.base_dir / job_id / "pages" / f"page_{page_number:03d}.png")

    def ensure_page_image(self, job_id: str, page_number: int, source_path: str) -> bool:
        """Kalıcı sayfa resmi yoksa yüklenen resim dosyasından oluşturur."""
        target = Path(self.get_page_image_path(job_id, page_number))
        if target.exists():
            return True
        source = Path(source_path)
        if source.suffix.lower() == ".pdf" or not source.is_file():
            return False

        # Yarım yazılmış bir resim kalıcı yolda hiç görünmesin
        partial = target.with_name(f"{target.stem}.{uuid.uuid4().hex}.tmp")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with Image.open(source) as image:
                if image.format == "PNG":
                    shutil.copyfile(source, partial)
                else:
                    # EXIF yönü bilerek aktarılmaz: OCR kutuları dosyadaki ham
                    # piksellere göredir, tarayıcı resmi döndürürse kayarlar.
                    image.convert("RGB").save(partial, "PNG")
            os.replace(partial, target)
        except Exception as e:
            raise InfrastructureException(f"Page image creation failed: {e}") from e
        finally:
            partial.unlink(missing_ok=True)
        return True

    def get_page_ocr_path(self, job_id: str, page_number: int) -> str:
        """Sayfa OCR JSON dosyasının yolunu döner: uploads/{job_id}/pages/page_001_ocr.json"""
        return str(self.base_dir / job_id / "pages" / f"page_{page_number:03d}_ocr.json")

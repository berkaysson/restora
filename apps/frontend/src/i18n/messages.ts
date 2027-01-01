/** Every text the interface shows, in each language. */

const en = {
  /** Locale for dates and times. */
  locale: "en-US",
  percent: (value: number | null) => `${value ?? 0}%`,
  close: "Close",
  cancel: "Cancel",

  startup: {
    failed: "Restora could not start",
    failedHint: "Try closing the app and opening it again.",
    starting: "Restora is getting ready",
    startingHint: "This may take a few seconds.",
  },

  header: {
    hide: "Hide header",
    show: "Show header",
    clear: "Clear",
    clearTitle: "Clear workspace",
    files: "Files",
    filesTitle: "View files",
    upload: "Upload",
    uploading: "Processing...",
    darkMode: "Switch to dark mode",
    lightMode: "Switch to light mode",
    language: "Language",
  },

  files: {
    title: "Uploaded files",
    empty: "No files found",
    open: "Open",
    delete: "Delete",
    deleteSelected: (count: number) => `Delete (${count})`,
    pages: (count: number) => `${count} pages`,
    singlePage: "Single page",
    confirmDelete: "Are you sure you want to delete this file?",
    confirmDeleteSelected: (count: number) =>
      count === 1
        ? "Are you sure you want to delete the selected file?"
        : `Are you sure you want to delete the ${count} selected files?`,
    deleteFailed: "The file could not be deleted.",
    deleteSelectedFailed: "The selected files could not be deleted.",
  },

  /** Settings asked before a file is uploaded. */
  preOcr: {
    title: "Pre-OCR settings",
    reading: "Reading the file...",
    unreadable:
      "This file could not be read. It may be damaged, password-protected or of an unsupported type (PDF, PNG and JPG work).",
    unreachable: "The file could not be checked. Close this window and try again.",
    singlePage: "This file has one page; there is nothing to select.",
    pages: "Pages to process",
    allPages: "All pages",
    somePages: "Specific pages",
    typePages: "Type the pages you want to process.",
    incomplete: "Continue with a page number, or * for the last page.",
    emptyEntry: "There is nothing between two commas.",
    invalid: (entry: string) => `"${entry}" is not a page or a page range.`,
    outside: (entry: string, total: number) =>
      `"${entry}" is outside the document, which has pages 1-${total}.`,
    backwards: (entry: string) =>
      `"${entry}" runs backwards; write the smaller page first.`,
    summary: (count: number, total: number) =>
      `${count} of ${total} pages will be processed`,
    moreRanges: (count: number) => `and ${count} more`,
    repeats: "Pages written more than once are processed once.",
    helpTitle: "How to write it",
    helpRange: "from page 1 to page 5",
    helpPage: "only page 7",
    helpToEnd: "from page 10 to the end",
    helpCombine: "Separate them with commas: 1-5,7,10-*",
    upload: (count: number) =>
      `Upload (${count} ${count === 1 ? "page" : "pages"})`,
  },

  navigation: {
    previousPage: "Previous page",
    nextPage: "Next page",
    selectedPages: (count: number) =>
      `${count} ${count === 1 ? "page" : "pages"} selected from the file`,
    zoomOut: "Zoom out (Ctrl + Scroll)",
    zoomIn: "Zoom in (Ctrl + Scroll)",
    resetZoom: "100% (Reset)",
    fit: "Fit to screen",
  },

  preview: {
    empty: "No document yet",
    imageAlt: "Scanned page",
  },

  editor: {
    empty: "No text yet",
    emptyHint: "Upload a document or start OCR to begin.",
    textView: "Text",
    textViewTitle: "Text lines view",
    layoutView: "Layout",
    layoutViewTitle: "Layout blocks view",
    confidenceView: "Confidence",
    confidenceViewTitle: "Confidence map view",
    labels: "Layers and labels",
    resetLabels: "Reset settings",
    viewSettings: "View settings",
    readingOrder: "Reading order",
    showReadingOrder: "Show reading order numbers",
    hideReadingOrder: "Hide reading order numbers",
    allPages: "All pages",
    thisPage: "This page",
    show: "Show",
    hide: "Hide",
    showOnAllPages: (label: string) => `Show on all pages: ${label}`,
    hideOnAllPages: (label: string) => `Hide on all pages: ${label}`,
    editLine: "Edit text",
    deleteLine: "Delete line",
    saveLine: "Save (Enter)",
    cancelLine: "Cancel (Escape)",
    noLabel: "No label",
    accuracy: (percent: number) => `Accuracy: ${percent}%`,
    critical: "Critical (0%)",
    reliable: "Reliable (90%+)",
    noBlocks: "No layout blocks found",
    noBlocksHint: "There is no layout analysis for this page",
    lineCount: (count: number) => `${count} ${count === 1 ? "LINE" : "LINES"}`,
    blockCount: (count: number) => `${count} ${count === 1 ? "BLOCK" : "BLOCKS"}`,
    averageConfidence: (percent: number) => `${percent}% CONFIDENCE`,
    rawFlow: "RAW FLOW",
    restoreLine: (deleted: number) => `Restore line (${deleted})`,
    restoreLineTitle: "Bring back the line of this page that was deleted last",
    resetPage: "Original text",
    resetPageTitle: "Undo all corrections and deleted lines on this page",
    confirmResetPage: "All corrections and deleted lines on this page will be undone. Continue?",
    saved: "Saved",
    saving: "Saving...",
    saveFailed: "Changes not saved",
    saveFailedHint: "The changes could not be saved. Restora keeps trying; do not close it yet.",
  },

  cleanup: {
    open: "Quick cleanup",
    openTitle: "Delete lines that are probably noise",
    title: "Quick cleanup",
    unlabelled: "Lines without a label",
    unlabelledHint: "Text that layout analysis could not assign to any part of the page.",
    lowConfidence: "Lines read with low confidence",
    below: (percent: number) => `Below ${percent}%`,
    found: (count: number) =>
      count === 0
        ? "No lines match these settings."
        : `${count} ${count === 1 ? "line" : "lines"} will be deleted:`,
    lineInfo: (page: number, percent: number) => `p. ${page} · ${percent}%`,
    more: (count: number) => `and ${count} more`,
    correctedKept: "Lines you have corrected are never deleted.",
    clean: (count: number) => `Delete lines (${count})`,
    undo: (count: number) => `Undo last cleanup (${count})`,
  },

  export: {
    title: "Export",
    format: "Export format",
    layoutPdf: "PDF (Layout)",
    layoutPdfHint:
      "Makes a searchable PDF with the text at its original position.",
    semanticPdf: "PDF (Semantic)",
    semanticPdfHint:
      "Makes flowing text in reading order, with headings and paragraphs.",
    markdownHint:
      "Makes a text file with headings, lists and paragraphs, for read-aloud and reader views.",
    dropPageMarks: "Leave out page headers and numbers",
    dropPageMarksHint:
      "Removes running headers, footers and page numbers, and joins paragraphs that go on on the next page.",
    from: (page: number) => `From: ${page}`,
    to: (page: number) => `To: ${page}`,
    firstPage: "First page",
    lastPage: "Last page",
    includeChanges: "Include changes",
    includeChangesHint:
      "Applies edits, deleted lines and hidden parts to the exported file. When off, the original text is used.",
    mergeHyphens: "Join hyphenated words",
    mergeHyphensHint:
      "Joins words that were split with a hyphen at the end of a line (e.g. exam- ple | example).",
    preparing: "Preparing...",
    download: (count: number) =>
      `Download (${count} ${count === 1 ? "page" : "pages"})`,
    noPages: "There are no pages to export.",
    failed: "The file could not be created.",
    /** Printed between the pages of a semantic PDF. */
    pageSeparator: (page: number) => `--- Page ${page} ---`,
  },

  /** What the loading overlay says is happening. */
  loading: {
    processing: "Processing...",
    uploading: "Uploading file...",
    opening: "Opening file...",
    analyzing: "Running AI analysis...",
    loadingPages: "Loading all pages...",
    cancelling: "Cancelling...",
  },

  overlay: {
    running: "AI processing",
    done: "Processing complete",
    doneHint: "The document was analyzed successfully",
    pages: (done: number, total: number) => `${done} / ${total} pages`,
    cancel: "Cancel processing",
    continue: "Continue",
  },

  processing: {
    pagesFailed: (count: number) =>
      `${count} ${count === 1 ? "page" : "pages"} could not be processed. Open the document again from "Files" to retry.`,
    loadPagesFailed: "The document's pages could not be loaded.",
    cancelFailed: "Processing could not be cancelled.",
    error: (reason: string) => `Something went wrong: ${reason}`,
    unknownError: "Unknown error",
  },

  logs: {
    title: "System logs",
    open: "Open system logs",
    close: "Close logs",
    clear: "Clear logs",
    empty: "No logs yet...",
    showStatus: "View processing status",
  },

  /** The OCR engines, named by what they are good at. */
  engines: {
    accurate: "Accurate",
    accurateHint: "Makes the fewest mistakes. Best for old books and Turkish.",
    accurateSlowHint:
      "Makes the fewest mistakes, but is slow on this computer: a page can take minutes.",
    fast: "Fast",
    fastHint: "Reads much quicker. May mix up some letters, especially in Turkish.",
    recommended: "Recommended",
    setupTitle: "How should Restora read your documents?",
    setupHint: "Pick one or both. You can change this later in the settings.",
    chooseOne: "Pick at least one",
    download: (size: string) => `Download (${size})`,
    later: "Not now",
    choiceTitle: "How should this document be read?",
    startsAfterDownload: "Still downloading. Your document starts when it is done.",
    settingsTitle: "Reading engines",
    settingsHint: "Download the ones you want, remove the ones you don't.",
    installed: "Ready",
    remove: "Remove",
    removing: "Removing",
    retry: "Try again",
    preparing: "Getting ready",
    installing: (name: string, percent: number | null) =>
      percent === null
        ? `Getting "${name}" ready`
        : `Downloading "${name}" (${percent}%)`,
    continuesHint: "If you close the app, it continues where it left off.",
    failed: (name: string) => `"${name}" could not be installed.`,
    errors: {
      network: "Check your internet connection and try again.",
      space: "There is not enough disk space. Free some up and try again.",
      damaged: "The downloaded file was damaged. Try again.",
      other: "Something went wrong. Try again.",
    },
    installFailed: "The download could not be started. Please try again.",
    confirmRemove: (name: string) =>
      `Remove "${name}"? Your documents are kept. You can download it again later.`,
    confirmStop: (name: string) => `Stop downloading "${name}"?`,
    inUse: "It is reading a document right now. You can remove it when that is done.",
    removeFailed: "It could not be removed. Please try again.",
  },

  ocr: {
    waiting:
      "Getting ready to read. Your document will start by itself.",
    disconnected: "Not connected",
    disconnectedTitle: "The backend cannot be reached",
    downloading: "Downloading",
    starting: "Starting OCR",
    startingTitle: "Loading the OCR models",
    stopped: "OCR off",
    stoppedTitle: "The OCR engine is not running; the next page restarts it",
    gpuTitle: "OCR runs on the graphics card",
    cpuTitle: "OCR runs on the processor (slow)",
    unknownDevice: "Unknown device",
  },
};

export type Messages = typeof en;

const tr: Messages = {
  locale: "tr-TR",
  percent: (value) => `%${value ?? 0}`,
  close: "Kapat",
  cancel: "İptal",

  startup: {
    failed: "Restora başlatılamadı",
    failedHint: "Uygulamayı kapatıp yeniden açmayı deneyin.",
    starting: "Restora hazırlanıyor",
    startingHint: "Bu birkaç saniye sürebilir.",
  },

  header: {
    hide: "Başlığı Gizle",
    show: "Başlığı Göster",
    clear: "Temizle",
    clearTitle: "Çalışmayı Temizle",
    files: "Dosyalar",
    filesTitle: "Dosyaları Görüntüle",
    upload: "Yükle",
    uploading: "İşleniyor...",
    darkMode: "Koyu Temaya Geç",
    lightMode: "Açık Temaya Geç",
    language: "Dil",
  },

  files: {
    title: "Yüklenen Dosyalar",
    empty: "Dosya bulunamadı",
    open: "Aç",
    delete: "Sil",
    deleteSelected: (count) => `Sil (${count})`,
    pages: (count) => `${count} Sayfa`,
    singlePage: "Tek Sayfa",
    confirmDelete: "Bu dosyayı silmek istediğinizden emin misiniz?",
    confirmDeleteSelected: (count) =>
      `Seçili ${count} dosyayı silmek istediğinizden emin misiniz?`,
    deleteFailed: "Dosya silinemedi.",
    deleteSelectedFailed: "Seçili dosyalar silinemedi.",
  },

  preOcr: {
    title: "OCR Öncesi Ayarlar",
    reading: "Dosya okunuyor...",
    unreadable:
      "Bu dosya okunamadı. Bozuk, şifreli ya da desteklenmeyen bir türde olabilir (PDF, PNG ve JPG desteklenir).",
    unreachable: "Dosya kontrol edilemedi. Bu pencereyi kapatıp yeniden deneyin.",
    singlePage: "Bu dosya tek sayfa; sayfa seçmeye gerek yok.",
    pages: "İşlenecek Sayfalar",
    allPages: "Tüm sayfalar",
    somePages: "Belirli sayfalar",
    typePages: "İşlemek istediğiniz sayfaları yazın.",
    incomplete: "Bir sayfa numarasıyla ya da son sayfa için * ile devam edin.",
    emptyEntry: "İki virgülün arası boş.",
    invalid: (entry) => `"${entry}" bir sayfa ya da sayfa aralığı değil.`,
    outside: (entry, total) =>
      `"${entry}" belgenin dışında; belgede 1-${total} arası sayfalar var.`,
    backwards: (entry) => `"${entry}" ters yazılmış; önce küçük sayfayı yazın.`,
    summary: (count, total) => `${total} sayfadan ${count} tanesi işlenecek`,
    moreRanges: (count) => `ve ${count} aralık daha`,
    repeats: "Birden fazla yazılan sayfalar bir kez işlenir.",
    helpTitle: "Nasıl yazılır?",
    helpRange: "1. sayfadan 5. sayfaya kadar",
    helpPage: "yalnızca 7. sayfa",
    helpToEnd: "10. sayfadan sona kadar",
    helpCombine: "Birden fazlasını virgülle ayırın: 1-5,7,10-*",
    upload: (count) => `Yükle (${count} sayfa)`,
  },

  navigation: {
    previousPage: "Önceki Sayfa",
    nextPage: "Sonraki Sayfa",
    selectedPages: (count) => `Dosyadan seçilen ${count} sayfa`,
    zoomOut: "Uzaklaştır (Ctrl + Scroll)",
    zoomIn: "Yakınlaştır (Ctrl + Scroll)",
    resetZoom: "%100 (Sıfırla)",
    fit: "Ekrana Sığdır",
  },

  preview: {
    empty: "Henüz belge yok",
    imageAlt: "Taranmış sayfa",
  },

  editor: {
    empty: "Henüz metin yok",
    emptyHint: "İşlem yapmak için bir belge yükleyin veya OCR işlemini başlatın.",
    textView: "Metin",
    textViewTitle: "Metin Satırları Görünümü",
    layoutView: "Mizanpaj",
    layoutViewTitle: "Mizanpaj Blokları Görünümü",
    confidenceView: "Güven",
    confidenceViewTitle: "Güven Haritası Görünümü",
    labels: "Katman ve Etiket Yönetimi",
    resetLabels: "Ayarları Sıfırla",
    viewSettings: "Görünüm Ayarları",
    readingOrder: "Okuma Sırası",
    showReadingOrder: "Okuma sırası numarasını göster",
    hideReadingOrder: "Okuma sırası numarasını gizle",
    allPages: "Tüm Sayfalar",
    thisPage: "Bu Sayfa",
    show: "Göster",
    hide: "Gizle",
    showOnAllPages: (label) => `Tüm sayfalarda göster: ${label}`,
    hideOnAllPages: (label) => `Tüm sayfalarda gizle: ${label}`,
    editLine: "Metni düzenle",
    deleteLine: "Satırı sil",
    saveLine: "Kaydet (Enter)",
    cancelLine: "İptal (Escape)",
    noLabel: "Etiketsiz",
    accuracy: (percent) => `Doğruluk: %${percent}`,
    critical: "Kritik (%0)",
    reliable: "Güvenli (%90+)",
    noBlocks: "Mizanpaj bloğu bulunamadı",
    noBlocksHint: "Bu sayfa için mizanpaj analizi mevcut değil",
    lineCount: (count) => `${count} SATIR`,
    blockCount: (count) => `${count} BLOK`,
    averageConfidence: (percent) => `%${percent} GÜVEN`,
    rawFlow: "HAM AKIŞ",
    restoreLine: (deleted) => `Satırı geri getir (${deleted})`,
    restoreLineTitle: "Bu sayfada en son silinen satırı geri getirir",
    resetPage: "Orijinal metin",
    resetPageTitle: "Bu sayfadaki tüm düzeltmeleri ve silinen satırları geri alır",
    confirmResetPage: "Bu sayfadaki tüm düzeltmeler ve silinen satırlar geri alınacak. Devam edilsin mi?",
    saved: "Kaydedildi",
    saving: "Kaydediliyor...",
    saveFailed: "Değişiklikler kaydedilmedi",
    saveFailedHint: "Değişiklikler kaydedilemedi. Restora denemeye devam ediyor; henüz kapatmayın.",
  },

  cleanup: {
    open: "Hızlı temizlik",
    openTitle: "Büyük olasılıkla gürültü olan satırları siler",
    title: "Hızlı Temizlik",
    unlabelled: "Etiketi olmayan satırlar",
    unlabelledHint: "Mizanpaj analizinin sayfanın hiçbir bölümüne yerleştiremediği metinler.",
    lowConfidence: "Düşük güvenle okunan satırlar",
    below: (percent) => `%${percent} altı`,
    found: (count) =>
      count === 0 ? "Bu ayarlara uyan satır yok." : `${count} satır silinecek:`,
    lineInfo: (page, percent) => `s. ${page} · %${percent}`,
    more: (count) => `ve ${count} satır daha`,
    correctedKept: "Sizin düzelttiğiniz satırlar hiçbir zaman silinmez.",
    clean: (count) => `Satırları sil (${count})`,
    undo: (count) => `Son temizliği geri al (${count})`,
  },

  export: {
    title: "Dışa Aktar",
    format: "Dışa Aktarma Formatı",
    layoutPdf: "PDF (Düzen)",
    layoutPdfHint:
      "Metinleri orijinal koordinatlarında konumlandırarak arama yapılabilir PDF üretir.",
    semanticPdf: "PDF (Semantik)",
    semanticPdfHint:
      "Metinleri okuma sırasına göre akışkan şekilde dizer, başlıkları ve paragrafları düzenler.",
    markdownHint:
      "Sesli okuma ve okuyucu görünümü için başlıkları, listeleri ve paragrafları olan bir metin dosyası üretir.",
    dropPageMarks: "Sayfa başlıklarını ve numaralarını çıkar",
    dropPageMarksHint:
      "Sayfa üstü ve altı yazılarını, sayfa numaralarını çıkarır; sonraki sayfada süren paragrafları birleştirir.",
    from: (page) => `Başlangıç: ${page}`,
    to: (page) => `Bitiş: ${page}`,
    firstPage: "Başlangıç Sayfası",
    lastPage: "Bitiş Sayfası",
    includeChanges: "Değişiklikleri Dahil Et",
    includeChangesHint:
      "Editörde yapılan düzenlemeleri, silinen satırları ve gizlenen bölümleri dışa aktarılan dosyaya yansıtır. Kapalıyken orijinal metin kullanılır.",
    mergeHyphens: "Satır Sonu Hece Birleştirme",
    mergeHyphensHint:
      "Satır sonuna sığmayan ve hece çizgisiyle ayrılan kelimeleri otomatik birleştirir (Örn: kamp- larında | kamplarında).",
    preparing: "Hazırlanıyor...",
    download: (count) => `İndir (${count} Sayfa)`,
    noPages: "Dışa aktarılacak sayfa bulunamadı.",
    failed: "Dosya oluşturulurken hata oluştu.",
    pageSeparator: (page) => `--- Sayfa ${page} ---`,
  },

  loading: {
    processing: "İşleniyor...",
    uploading: "Dosya yükleniyor...",
    opening: "Dosya açılıyor...",
    analyzing: "AI Analizi yapılıyor...",
    loadingPages: "Tüm sayfalar indiriliyor...",
    cancelling: "İptal ediliyor...",
  },

  overlay: {
    running: "AI İşleniyor",
    done: "İşlem Tamamlandı",
    doneHint: "Belge başarıyla analiz edildi",
    pages: (done, total) => `${done} / ${total} Sayfa`,
    cancel: "İşlemi İptal Et",
    continue: "Devam Et",
  },

  processing: {
    pagesFailed: (count) =>
      `${count} sayfa işlenemedi. Belgeyi "Dosyalar" listesinden yeniden açarak bu sayfaları tekrar deneyebilirsiniz.`,
    loadPagesFailed: "Belgenin sayfaları yüklenemedi.",
    cancelFailed: "İptal işlemi başarısız oldu.",
    error: (reason) => `Hata oluştu: ${reason}`,
    unknownError: "Bilinmeyen hata",
  },

  logs: {
    title: "Sistem Günlükleri",
    open: "Sistem Günlüklerini Aç",
    close: "Günlükleri Kapat",
    clear: "Günlükleri Temizle",
    empty: "Henüz günlük kaydı yok...",
    showStatus: "İşlem Durumunu Görüntüle",
  },

  engines: {
    accurate: "Hassas",
    accurateHint: "En az hatayı yapar. Eski kitaplar ve Türkçe için en iyisi.",
    accurateSlowHint:
      "En az hatayı yapar ama bu bilgisayarda yavaştır: bir sayfa dakikalar sürebilir.",
    fast: "Hızlı",
    fastHint: "Çok daha çabuk okur. Bazı harfleri, özellikle Türkçe olanları karıştırabilir.",
    recommended: "Önerilen",
    setupTitle: "Restora belgelerinizi nasıl okusun?",
    setupHint: "Birini ya da ikisini seçin. Sonradan ayarlardan değiştirebilirsiniz.",
    chooseOne: "En az birini seçin",
    download: (size) => `İndir (${size})`,
    later: "Şimdi değil",
    choiceTitle: "Bu belge nasıl okunsun?",
    startsAfterDownload: "Hâlâ indiriliyor. Belgeniz indirme bitince başlar.",
    settingsTitle: "Okuma motorları",
    settingsHint: "İstediğinizi indirin, istemediğinizi kaldırın.",
    installed: "Hazır",
    remove: "Kaldır",
    removing: "Kaldırılıyor",
    retry: "Yeniden dene",
    preparing: "Hazırlanıyor",
    installing: (name, percent) =>
      percent === null ? `"${name}" hazırlanıyor` : `"${name}" indiriliyor (%${percent})`,
    continuesHint: "Uygulamayı kapatırsanız kaldığı yerden devam eder.",
    failed: (name) => `"${name}" kurulamadı.`,
    errors: {
      network: "İnternet bağlantınızı kontrol edip yeniden deneyin.",
      space: "Diskte yeterli yer yok. Yer açıp yeniden deneyin.",
      damaged: "İndirilen dosya bozuk çıktı. Yeniden deneyin.",
      other: "Bir şeyler ters gitti. Yeniden deneyin.",
    },
    installFailed: "İndirme başlatılamadı. Lütfen yeniden deneyin.",
    confirmRemove: (name) =>
      `"${name}" kaldırılsın mı? Belgeleriniz silinmez. İsterseniz sonra yeniden indirebilirsiniz.`,
    confirmStop: (name) => `"${name}" indirmesi durdurulsun mu?`,
    inUse: "Şu anda bir belge okuyor. Bitince kaldırabilirsiniz.",
    removeFailed: "Kaldırılamadı. Lütfen yeniden deneyin.",
  },

  ocr: {
    waiting: "Okuma hazırlanıyor. Belgeniz kendiliğinden başlayacak.",
    disconnected: "Bağlantı yok",
    disconnectedTitle: "Backend'e bağlanılamıyor",
    downloading: "İndiriliyor",
    starting: "OCR başlatılıyor",
    startingTitle: "OCR modelleri yükleniyor",
    stopped: "OCR kapalı",
    stoppedTitle: "OCR motoru çalışmıyor; sonraki sayfada yeniden başlatılır",
    gpuTitle: "OCR ekran kartında çalışıyor",
    cpuTitle: "OCR işlemcide çalışıyor (yavaş)",
    unknownDevice: "Cihaz bilinmiyor",
  },
};

export const MESSAGES = { en, tr };

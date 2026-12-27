; Folders the app creates itself (see src/main.rs). The installer does not know
; them. An update runs the uninstaller too and must keep everything.
!macro NSIS_HOOK_POSTUNINSTALL
  ${If} $UpdateMode <> 1
    ; Downloaded by the app; it can download them again.
    RMDir /r "$LOCALAPPDATA\Restora\worker"
    RMDir /r "$LOCALAPPDATA\Restora\models"
    RMDir "$LOCALAPPDATA\Restora"
    ; The user's documents: only if they ticked "delete application data".
    ${If} $DeleteAppDataCheckboxState = 1
      RMDir /r "$APPDATA\Restora"
    ${EndIf}
  ${EndIf}
!macroend

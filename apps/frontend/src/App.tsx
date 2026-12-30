import { LogProvider } from "./context/LogContext";
import { LayoutProvider } from "./context/LayoutContext";
import { AnalysisProvider } from "./context/AnalysisContext";
import { EditorProvider } from "./context/EditorContext";
import { MainLayout } from "./components/MainLayout";
import { SetupGate } from "./components/SetupGate";

function App() {
  return (
    <LogProvider>
      <LayoutProvider>
        <AnalysisProvider>
          <EditorProvider>
            <SetupGate>
              <MainLayout />
            </SetupGate>
          </EditorProvider>
        </AnalysisProvider>
      </LayoutProvider>
    </LogProvider>
  );
}

export default App;

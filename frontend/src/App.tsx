import { Route, Routes } from "react-router-dom";
import NavBar from "./components/NavBar";
import AdminPage from "./pages/AdminPage";
import AdminUserSummaryPage from "./pages/AdminUserSummaryPage";
import AuthPage from "./pages/AuthPage";
import BossSelectionPage from "./pages/BossSelectionPage";
import BossDashboardPage from "./pages/BossDashboardPage";
import CompanionPage from "./pages/CompanionPage";
import FightReportPage from "./pages/FightReportPage";
import FightSummaryPage from "./pages/FightSummaryPage";
import HomePage from "./pages/HomePage";
import MovesetPage from "./pages/MovesetPage";
import RecordingReportPage from "./pages/RecordingReportPage";
import RecordingsPage from "./pages/RecordingsPage";
import UploadRecordingPage from "./pages/UploadRecordingPage";

export default function App() {
  return (
    <>
      <NavBar />
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/login" element={<AuthPage mode="login" />} />
        <Route path="/register" element={<AuthPage mode="register" />} />
        <Route path="/bosses" element={<BossSelectionPage />} />
        <Route path="/bosses/:bossId" element={<BossDashboardPage />} />
        <Route path="/bosses/:bossId/moves" element={<MovesetPage />} />
        <Route path="/recordings" element={<RecordingsPage />} />
        <Route path="/recordings/upload" element={<UploadRecordingPage />} />
        <Route path="/recordings/:recordingId" element={<RecordingReportPage />} />
        <Route path="/companion" element={<CompanionPage />} />
        <Route path="/fights/summary" element={<FightSummaryPage />} />
        <Route path="/fights/:fightId" element={<FightReportPage />} />
        <Route path="/admin" element={<AdminPage />} />
        <Route path="/admin/recordings/:recordingId" element={<RecordingReportPage admin />} />
        <Route path="/admin/fights/:fightId" element={<FightReportPage admin />} />
        <Route path="/admin/users/:userId/summary" element={<AdminUserSummaryPage />} />
      </Routes>
    </>
  );
}

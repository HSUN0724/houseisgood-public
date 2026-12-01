import { Link, Route, Routes } from "react-router-dom";
import HouseListPage from "./pages/HouseListPage";
import HouseDetailPage from "./pages/HouseDetailPage";
import AnalysisResultsPage from "./pages/AnalysisResultsPage";
import AnalysisTray from "./components/AnalysisTray";
import styles from "./App.module.css";

export default function App() {
  return (
    <div className={styles.shell}>
      <header className={styles.header}>
        <Link to="/" className={styles.brand}>
          房屋資訊
        </Link>
      </header>
      <main className={styles.main}>
        <Routes>
          <Route path="/" element={<HouseListPage />} />
          <Route path="/houses/:houseId" element={<HouseDetailPage />} />
          <Route path="/analysis" element={<AnalysisResultsPage />} />
        </Routes>
      </main>
      <AnalysisTray />
    </div>
  );
}

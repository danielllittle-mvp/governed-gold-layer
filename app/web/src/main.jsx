import "@fontsource-variable/archivo/wdth.css";
import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import Catalog from "./Catalog.jsx";
import Health from "./Health.jsx";
import Reconciliation from "./Reconciliation.jsx";
import Scorecard from "./Scorecard.jsx";
import "./styles.css";

const PAGES = {
  reconciliation: ["Reconciliation", Reconciliation],
  scorecard: ["Game scorecard", Scorecard],
  metrics: ["Metric catalog", Catalog],
  health: ["Data health", Health],
};

const currentPage = () => {
  const name = window.location.hash.slice(1);
  return name in PAGES ? name : "reconciliation";
};

function App() {
  const [page, setPage] = useState(currentPage);

  useEffect(() => {
    const update = () => setPage(currentPage());
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);

  const [title, Page] = PAGES[page];
  useEffect(() => {
    document.title = `${title} | Governed Gold Layer`;
  }, [title]);

  return (
    <>
      <header className="masthead">
        <span className="masthead-name">Governed Gold Layer</span>
        <nav aria-label="Pages">
          {Object.entries(PAGES).map(([name, [label]]) => (
            <a key={name} href={`#${name}`} aria-current={name === page ? "page" : undefined}>
              {label}
            </a>
          ))}
        </nav>
      </header>
      <main>
        <Page />
      </main>
      <footer>All data is synthetic.</footer>
    </>
  );
}

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <App />
  </StrictMode>,
);

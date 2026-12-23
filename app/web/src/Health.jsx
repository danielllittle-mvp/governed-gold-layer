import { timeName, useData, Waiting } from "./data.jsx";

function Tests({ tests }) {
  if (!tests) {
    return <p>No results for this environment. Run dbt build on this computer to see them here.</p>;
  }
  const problem = tests.failed > 0;
  return (
    <>
      <p className={problem ? "verdict verdict-problem" : "verdict"}>
        <span aria-hidden="true">{problem ? "✕" : "✓"}</span> {tests.passed} passed,{" "}
        {tests.warned} warned, {tests.failed} failed
      </p>
      <p>Last run {timeName(tests.at)}, on this computer.</p>
    </>
  );
}

export default function Health() {
  const { data, error } = useData("/api/health");
  if (!data) return <Waiting error={error} />;

  const batches = new Set(data.quarantined.map((item) => item.batch)).size;
  return (
    <>
      <h1>
        {data.last_published
          ? `Silver was last loaded ${timeName(data.last_published)}.`
          : "Silver has not been loaded yet."}
      </h1>
      <p className="lede">
        Showing the {data.target === "prod" ? "production" : "development"} environment.
      </p>
      <section>
        <h2>Tests</h2>
        <Tests tests={data.tests} />
      </section>
      <section>
        <h2>Quarantined batches</h2>
        {batches === 0 ? (
          <p>None. Every batch passed its checks.</p>
        ) : (
          <table className="figures quarantine">
            <thead>
              <tr>
                <th scope="col">Batch</th>
                <th scope="col">Table</th>
                <th scope="col">Reason</th>
                <th scope="col">Rows</th>
                <th scope="col">Stopped</th>
              </tr>
            </thead>
            <tbody>
              {data.quarantined.map((item) => (
                <tr key={`${item.batch}${item.table}${item.failure}${item.at}`}>
                  <th scope="row">{item.batch}</th>
                  <td>{item.table}</td>
                  <td>{item.failure}</td>
                  <td>{item.rows}</td>
                  <td>{timeName(item.at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </>
  );
}

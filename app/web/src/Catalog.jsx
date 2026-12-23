import { ownerName, useData, Waiting } from "./data.jsx";

export default function Catalog() {
  const { data, error } = useData("/api/metrics");
  if (!data) return <Waiting error={error} />;

  const waiting = data.filter((metric) => !metric.verified).length;
  const owners = [...new Set(data.map((metric) => metric.owner))];
  return (
    <>
      <h1>{data.length} metrics, each defined once.</h1>
      <p className="lede">
        {waiting
          ? `${waiting} ${waiting === 1 ? "is" : "are"} waiting for approval and cannot be published to production.`
          : "Every definition has been approved by its owner."}
      </p>
      {owners.map((owner) => (
        <section key={owner} className="owner">
          <h2>{ownerName(owner)}</h2>
          <dl>
            {data
              .filter((metric) => metric.owner === owner)
              .map((metric) => (
                <div key={metric.name} className="metric">
                  <dt>
                    <code>{metric.name}</code>
                    {!metric.verified && <span className="tag">Waiting for approval</span>}
                  </dt>
                  <dd>
                    <p>{metric.description}</p>
                    <p className="used-by">
                      Used by {metric.consumers.map(ownerName).join(", ")}
                    </p>
                    <details>
                      <summary>Calculation</summary>
                      <code className="calculation">{metric.calculation}</code>
                      <p>
                        Published in <code>{metric.view}</code>
                      </p>
                    </details>
                  </dd>
                </div>
              ))}
          </dl>
        </section>
      ))}
    </>
  );
}

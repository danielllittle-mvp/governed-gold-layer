import { useState } from "react";
import { change, money, monthName, useData, Waiting } from "./data.jsx";

/** Place every row of the walk on one shared dollar scale. */
function layOut(walk) {
  const rows = [{ ...walk.start, kind: "total", from: 0, to: walk.start.amount }];
  let running = walk.start.amount;
  const add = (steps) => {
    for (const step of steps) {
      rows.push({ ...step, kind: "step", from: running, to: running + step.amount });
      running += step.amount;
    }
  };
  add(walk.deductions);
  rows.push({ ...walk.middle, kind: "total", from: 0, to: walk.middle.amount });
  running = walk.middle.amount;
  add(walk.timing);
  rows.push({ ...walk.end, kind: "total", from: 0, to: walk.end.amount });

  const ends = rows.flatMap((row) => [row.from, row.to]);
  const low = Math.min(0, ...ends);
  const span = Math.max(...ends, 1) - low;
  return rows.map((row) => ({
    ...row,
    left: ((Math.min(row.from, row.to) - low) / span) * 100,
    width: (Math.abs(row.to - row.from) / span) * 100,
    edge: ((row.to - low) / span) * 100,
  }));
}

function Row({ row, last }) {
  const total = row.kind === "total";
  const direction = total ? "total" : row.amount < 0 ? "less" : "more";
  return (
    <tr className={`walk-${row.kind}`}>
      <th scope="row">
        {row.label}
        <small>{total ? `Counted by ${row.dated_by}` : null}</small>
      </th>
      <td className="walk-plot">
        <div className="track" aria-hidden="true">
          <span
            className={`bar bar-${direction}`}
            style={{ left: `${row.left}%`, width: `${row.width}%` }}
          />
          {!last && <span className="connector" style={{ left: `${row.edge}%` }} />}
        </div>
      </td>
      <td className="amount">{total ? money(row.amount) : change(row.amount)}</td>
      <td className="walk-metric">
        <code>{row.metric}</code>
      </td>
    </tr>
  );
}

function Finding({ walk }) {
  const { start, end, month } = walk;
  const gap = start.amount - end.amount;
  const when = month ? `in ${monthName(month)}` : "for the season";
  if (Math.round(gap) === 0) {
    return <h1>Box office and corporate report the same revenue {when}.</h1>;
  }
  return (
    <h1>
      Corporate reports {money(Math.abs(gap))} {gap > 0 ? "less" : "more"} than the box office{" "}
      {when}.
    </h1>
  );
}

export default function Reconciliation() {
  const [month, setMonth] = useState("");
  const months = useData("/api/months");
  const walk = useData(`/api/reconciliation${month ? `?month=${month}` : ""}`);
  const rows = walk.data ? layOut(walk.data) : [];

  return (
    <>
      <div className="controls">
        <label htmlFor="period">Period</label>
        <select id="period" value={month} onChange={(event) => setMonth(event.target.value)}>
          <option value="">Whole season</option>
          {(months.data ?? []).map((value) => (
            <option key={value} value={value}>
              {monthName(value)}
            </option>
          ))}
        </select>
        <span className="reloading" role="status">
          {walk.loading && walk.data ? "Updating" : ""}
        </span>
      </div>
      {!walk.data ? (
        <Waiting error={walk.error} />
      ) : (
        <div aria-busy={walk.loading}>
          <Finding walk={walk.data} />
          <p className="lede">
            {walk.data.month
              ? "Both are correct. The box office counts a ticket when it is sold, with fees and taxes. Corporate counts it when the game is played, without them."
              : "Both are correct. The box office includes fees, taxes and tickets that were later refunded. Corporate does not."}
          </p>
          <table className="walk">
            <caption className="hidden">
              Steps from box office gross to corporate revenue
            </caption>
            <thead className="hidden">
              <tr>
                <th scope="col">Step</th>
                <th scope="col">Chart</th>
                <th scope="col">Amount</th>
                <th scope="col">Metric</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, index) => (
                <Row key={row.id ?? row.label} row={row} last={index === rows.length - 1} />
              ))}
            </tbody>
          </table>
          {walk.data.unexplained ? (
            <p className="verdict verdict-problem" role="alert">
              <span aria-hidden="true">✕</span> {money(Math.abs(walk.data.unexplained))} is
              unexplained. Run the metric view check before using these figures.
            </p>
          ) : (
            <p className="verdict">
              <span aria-hidden="true">✓</span> Every dollar of the difference is explained.
            </p>
          )}
        </div>
      )}
    </>
  );
}

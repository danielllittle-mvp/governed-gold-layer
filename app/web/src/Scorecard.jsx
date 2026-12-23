import { useState } from "react";
import { dayName, exactMoney, money, percent, ratio, useData, Waiting } from "./data.jsx";

const TEAM_METRICS = [
  ["points_per_possession", "Points per possession", ratio],
  ["points_per_possession_competitive", "Points per possession, without garbage time", ratio],
  ["effective_field_goal_pct", "Effective field goal percentage", percent],
];
const BUSINESS_METRICS = [
  ["net_ticket_revenue", "Net ticket revenue", "Ticketing", money],
  ["average_ticket_price", "Average ticket price", "Ticketing", exactMoney],
  ["sponsorship_delivery_rate", "Sponsorship delivered", "Partnerships", percent],
  ["total_game_revenue", "Total game revenue", "Corporate reporting", money],
];

export default function Scorecard() {
  const games = useData("/api/games");
  const [chosen, setChosen] = useState("");
  const game = games.data?.find((item) => item.game_id === chosen) ?? games.data?.at(-1);
  const card = useData(game ? `/api/games/${game.game_id}` : null);

  if (!games.data) return <Waiting error={games.error} />;
  if (!game) return <p className="notice">No games are loaded yet. Load the season batch first.</p>;

  return (
    <>
      <div className="controls">
        <label htmlFor="game">Game</label>
        <select id="game" value={game.game_id} onChange={(event) => setChosen(event.target.value)}>
          {games.data.map((item) => (
            <option key={item.game_id} value={item.game_id}>
              {dayName(item.game_date)}: {item.home} and {item.away}
            </option>
          ))}
        </select>
        <span className="reloading" role="status">
          {card.loading && card.data ? "Updating" : ""}
        </span>
      </div>
      <h1>
        {game.home} {game.home_score}, {game.away} {game.away_score}
      </h1>
      <p className="lede">One game, as each department measures it. {dayName(game.game_date)}.</p>
      {!card.data ? (
        <Waiting error={card.error} />
      ) : (
        <div className="pair" aria-busy={card.loading}>
          <table className="figures">
            <caption>On the court</caption>
            <thead>
              <tr>
                <th scope="col">Measure</th>
                <th scope="col">{game.home}</th>
                <th scope="col">{game.away}</th>
              </tr>
            </thead>
            <tbody>
              {TEAM_METRICS.map(([name, label, format]) => (
                <tr key={name}>
                  <th scope="row">{label}</th>
                  <td>{format(card.data.teams[game.home_id]?.[name])}</td>
                  <td>{format(card.data.teams[game.away_id]?.[name])}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <table className="figures">
            <caption>Off the court</caption>
            <thead>
              <tr>
                <th scope="col">Measure</th>
                <th scope="col">Result</th>
              </tr>
            </thead>
            <tbody>
              {BUSINESS_METRICS.map(([name, label, owner, format]) => (
                <tr key={name}>
                  <th scope="row">
                    {label}
                    <small>{owner}</small>
                  </th>
                  <td>{format(card.data.business[name])}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

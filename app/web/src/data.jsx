import { useEffect, useState } from "react";

/** Load JSON from the service.  Keeps the previous result while reloading. */
export function useData(path) {
  const [state, setState] = useState({ data: null, error: null, loading: true });

  useEffect(() => {
    if (!path) return undefined;
    const request = new AbortController();
    setState((previous) => ({ ...previous, error: null, loading: true }));
    fetch(path, { signal: request.signal })
      .then(async (response) => {
        const body = await response.json();
        if (!response.ok) throw new Error(body.detail);
        setState({ data: body, error: null, loading: false });
      })
      .catch((error) => {
        if (error.name === "AbortError") return;
        setState({ data: null, error: error.message, loading: false });
      });
    return () => request.abort();
  }, [path]);

  return state;
}

/** Show a message until the data is ready. */
export function Waiting({ error }) {
  if (!error) {
    return (
      <p className="notice" role="status">
        Asking Databricks. The first request can take a minute while the warehouse starts.
      </p>
    );
  }
  return (
    <div className="notice notice-problem" role="alert">
      <strong>The figures could not be loaded.</strong> Check that the service is running and
      that <code>source .env</code> was run first, then reload this page.
    </div>
  );
}

const dollars = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 0,
});
const cents = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

export const money = (value) => (value == null ? "No data" : dollars.format(value));
export const exactMoney = (value) => (value == null ? "No data" : cents.format(value));
export const percent = (value) => (value == null ? "No data" : `${(value * 100).toFixed(1)}%`);
export const ratio = (value) => (value == null ? "No data" : value.toFixed(3));

export const change = (value) => {
  if (Math.round(value) === 0) return dollars.format(0);
  return `${value < 0 ? "\u2212" : "+"}${dollars.format(Math.abs(value))}`;
};

const inUtc = (options) => new Intl.DateTimeFormat("en-US", { ...options, timeZone: "UTC" });
const monthFormat = inUtc({ month: "long", year: "numeric" });
const dayFormat = inUtc({ month: "short", day: "numeric", year: "numeric" });
const timeFormat = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeStyle: "short" });

export const monthName = (month) => monthFormat.format(new Date(`${month}-01T00:00:00Z`));
export const dayName = (day) => dayFormat.format(new Date(`${day}T00:00:00Z`));
/** The service reports times in UTC.  Show them in the reader's time zone. */
export const timeName = (time) => {
  const zoned = /Z$|[+-]\d\d:\d\d$/.test(time) ? time : `${time}Z`;
  return timeFormat.format(new Date(zoned));
};
export const ownerName = (owner) =>
  owner.charAt(0).toUpperCase() + owner.slice(1).replaceAll("_", " ");

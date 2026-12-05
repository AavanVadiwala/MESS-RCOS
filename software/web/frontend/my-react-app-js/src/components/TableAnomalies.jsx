// Dashboard tab that lists the anomalies found by analysis/anomaly/detect.py.
import { useEffect, useState } from "react";

// Polls GET /api/anomalies and shows each event in a table.
function TableAnomalies({ intervalMs = 10000 }) {
  const [rows, setRows] = useState([]);
  const [error, setError] = useState(null);

  useEffect(() => {
    // Fetches the newest anomalies, keeping the error message if the request fails.
    async function load() {
      try {
        const res = await fetch("/api/anomalies");
        const body = await res.json();
        if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
        setRows(body);
        setError(null);
      } catch (err) {
        setError(err.message);
      }
    }

    load();
    const id = setInterval(load, intervalMs);
    return () => clearInterval(id);
  }, [intervalMs]);

  return (
    <>
      {error && <p style={{ color: "red" }}>Error: {error}</p>}
      {!error && rows.length === 0 && <p>No anomalies detected yet.</p>}
      <table>
        <thead>
          <tr>
            <th>Started</th>
            <th>Event</th>
            <th>Sensors</th>
            <th>Location</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td>{new Date(r.started_at).toLocaleString()}</td>
              <td>{r.kind}</td>
              <td>{r.channels}</td>
              <td>{r.loc}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

export default TableAnomalies;

import { useState } from "react";
import { api } from "../api/client";
import useAsync from "../lib/useAsync";
import { Alert, Card, Field, Input, Loading, PageHeader } from "../components/ui";

export default function AdminRolePermissions() {
  const { data, loading, error } = useAsync(() => api.get("/api/admin/permissions"), []);
  const [search, setSearch] = useState("");
  const roles = data ? Object.keys(data) : [];
  const permissions = data ? [...new Set(Object.values(data).flat())].filter((p) => !search || p.includes(search.toLowerCase())).sort() : [];

  return (
    <div className="stack" style={{ gap: 18 }}>
      <PageHeader title="Role & Permissions" subtitle="Current platform role-to-permission mapping enforced by the backend." />
      {loading ? <Loading /> : error ? <Alert tone="danger">{error.message}</Alert> : <>
        <Card><Field label="Find permission"><Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="For example datasets.write" /></Field></Card>
        <Card pad={false}>
          <div className="card-head"><h3>Permission matrix</h3></div>
          <div className="card-body"><div className="table-wrap"><table>
            <thead><tr><th>Permission</th>{roles.map((role) => <th key={role}>{role}</th>)}</tr></thead>
            <tbody>{permissions.map((permission) => <tr key={permission}>
              <td><span className="mono">{permission}</span></td>
              {roles.map((role) => <td key={role}>{data[role].includes(permission) ? <span className="badge ok">Allowed</span> : <span className="muted">—</span>}</td>)}
            </tr>)}</tbody>
          </table></div></div>
        </Card>
        <Alert tone="info">The frontend navigation is role-aware, but every permission is also enforced by FastAPI dependencies on the backend.</Alert>
      </>}
    </div>
  );
}

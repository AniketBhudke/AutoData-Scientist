import { Database } from "lucide-react";
import { Link } from "react-router-dom";
import { useDatasets } from "../context/DatasetContext";
import { Empty, Loading } from "./ui";

export default function RequireDataset({ children }) {
  const { active, loading } = useDatasets();
  if (loading) return <Loading />;
  if (!active) return <Empty icon={Database} title="No dataset selected" text="Upload a CSV, Excel or JSON file to unlock the dashboard, ML Studio and the AI assistant." action={<Link className="btn btn-primary" to="/datasets">Upload a dataset</Link>} />;
  return children;
}

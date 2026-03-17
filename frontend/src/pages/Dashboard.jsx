import { useQuery } from "@tanstack/react-query"
import { getRisks } from "../api/client"
import KPICard from "../components/KPICard"

function Dashboard() {
  const { data, isLoading } = useQuery({
    queryKey: ["risks"],
    queryFn: getRisks,
  })

  if (isLoading) return <div>Loading...</div>

  const high = data.filter((r) => r.risk_band === "HIGH").length
  const medium = data.filter((r) => r.risk_band === "MEDIUM").length
  const low = data.filter((r) => r.risk_band === "LOW").length

  return (
    <div>
      <h1 className="text-2xl mb-6">Dashboard</h1>

      <div className="grid grid-cols-3 gap-4">
        <KPICard title="High Risk" value={high} />
        <KPICard title="Medium Risk" value={medium} />
        <KPICard title="Low Risk" value={low} />
      </div>
    </div>
  )
}

export default Dashboard
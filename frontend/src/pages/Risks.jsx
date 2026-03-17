import { useQuery } from "@tanstack/react-query"
import { getRisks } from "../api/client"
import RiskRow from "../components/RiskRow"

function Risks() {
  const { data, isLoading } = useQuery({
    queryKey: ["risks"],
    queryFn: getRisks,
  })

  if (isLoading) return <div>Loading...</div>

  return (
    <div>
      <h1 className="text-2xl mb-4">Risk Queue</h1>

      <table className="w-full bg-white shadow rounded">
        <thead>
          <tr className="border-b">
            <th className="p-2 text-left">Taxpayer</th>
            <th className="p-2 text-left">Score</th>
            <th className="p-2 text-left">Band</th>
            <th className="p-2 text-left">Rank</th>
          </tr>
        </thead>

        <tbody>
          {data.map((risk) => (
            <RiskRow key={risk.taxpayer_id} risk={risk} />
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default Risks
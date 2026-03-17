import { Link } from "react-router-dom"

function RiskRow({ risk }) {
  return (
    <tr className="border-b">
      <td className="p-2">
        <Link
          className="text-blue-600"
          to={`/entity/${risk.taxpayer_id}`}
        >
          {risk.taxpayer_id}
        </Link>
      </td>

      <td className="p-2">{risk.final_score.toFixed(3)}</td>

      <td className="p-2">{risk.risk_band}</td>

      <td className="p-2">{risk.rank}</td>
    </tr>
  )
}

export default RiskRow
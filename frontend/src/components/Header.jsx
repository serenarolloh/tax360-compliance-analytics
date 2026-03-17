import { Link } from "react-router-dom"

function Header() {
  return (
    <div className="bg-blue-600 text-white p-4 flex justify-between">
      <div className="font-bold text-lg">Tax360 Compliance Analytics</div>

      <div className="space-x-4">
        <Link to="/">Dashboard</Link>
        <Link to="/risks">Risk Queue</Link>
      </div>
    </div>
  )
}

export default Header
import { Routes, Route } from "react-router-dom"
import Dashboard from "./pages/Dashboard"
import Risks from "./pages/Risks"
import Entity from "./pages/Entity"
import Header from "./components/Header"

function App() {
  return (
    <div className="min-h-screen bg-gray-100">
      <Header />

      <div className="p-6">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/risks" element={<Risks />} />
          <Route path="/entity/:taxpayerId" element={<Entity />} />
        </Routes>
      </div>
    </div>
  )
}

export default App
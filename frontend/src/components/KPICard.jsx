function KPICard({ title, value }) {
  return (
    <div className="bg-white shadow rounded p-4">
      <div className="text-gray-500">{title}</div>
      <div className="text-2xl font-bold">{value}</div>
    </div>
  )
}

export default KPICard
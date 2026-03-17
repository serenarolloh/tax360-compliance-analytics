import axios from "axios"

const API = axios.create({
  baseURL: "http://localhost:8080",
})

export const getRisks = async () => {
  const res = await API.get("/risks")
  return res.data
}

export const getEntity = async (taxpayerId) => {
  const res = await API.get(`/entity/${taxpayerId}`)
  return res.data
}

export const getScore = async (taxpayerId) => {
  const res = await API.get(`/score/${taxpayerId}`)
  return res.data
}
// AI-generated frontend implementation (entire file).
import axios from 'axios'

export const api = axios.create({ baseURL: '/api/v1', timeout: 100000 })

export function message(error) {
  return error.response?.data?.error?.message || 'Could not reach SipWise. Check the connection and try again.'
}

export const alcoholLabel = {
  alcoholic: 'Alcoholic', non_alcoholic: 'Alcohol-free', optional: 'Optional alcohol', unknown: 'Classification unavailable'
}

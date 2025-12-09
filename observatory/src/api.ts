import { client } from './api-client/client.gen'
import { config } from './config'
import { getToken, initiateLogin } from './auth'

client.setConfig({
  baseUrl: config.apiBaseUrl,
})

client.interceptors.request.use((request) => {
  const token = getToken()
  if (token) {
    request.headers.set('Authorization', `Bearer ${token}`)
  }
  return request
})

client.interceptors.response.use((response) => {
  if (response.status === 401) {
    initiateLogin()
  }
  return response
})

export { config }
export * from './api-client'

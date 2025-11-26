import { FC, useContext, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { AppContext } from './AppContext'
import type { PublicPolicyVersionRow } from './repo'
import { formatDate, formatRelativeTime } from './utils/datetime'

type Policy = {
  id: string
  name: string
  user_id: string
  created_at: string
  latest_version: number
  version_count: number
}

type LoadState<T> = {
  data: T
  loading: boolean
  error: string | null
}

const groupPolicyVersions = (versions: PublicPolicyVersionRow[]): Policy[] => {
  const policyMap = new Map<string, Policy>()

  for (const pv of versions) {
    const existing = policyMap.get(pv.policy_id)
    if (!existing) {
      policyMap.set(pv.policy_id, {
        id: pv.policy_id,
        name: pv.name,
        user_id: pv.user_id,
        created_at: pv.policy_created_at,
        latest_version: pv.version,
        version_count: 1,
      })
    } else {
      existing.version_count += 1
      if (pv.version > existing.latest_version) {
        existing.latest_version = pv.version
      }
    }
  }

  const policies = Array.from(policyMap.values())
  policies.sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())
  return policies
}

export const PoliciesPage: FC = () => {
  const { repo } = useContext(AppContext)
  const [policiesState, setPoliciesState] = useState<LoadState<Policy[]>>({
    data: [],
    loading: true,
    error: null,
  })
  const [nameFilter, setNameFilter] = useState('')

  useEffect(() => {
    let isMounted = true

    const loadPolicies = async () => {
      setPoliciesState((prev) => ({ ...prev, loading: true, error: null }))
      try {
        const response = await repo.getPolicies({ limit: 500 })
        if (isMounted) {
          const policies = groupPolicyVersions(response.entries)
          setPoliciesState({ data: policies, loading: false, error: null })
        }
      } catch (error: any) {
        if (isMounted) {
          setPoliciesState({
            data: [],
            loading: false,
            error: error.message ?? 'Failed to load policies',
          })
        }
      }
    }

    void loadPolicies()

    return () => {
      isMounted = false
    }
  }, [repo])

  const filteredPolicies = policiesState.data.filter((policy) =>
    policy.name.toLowerCase().includes(nameFilter.toLowerCase())
  )

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold text-gray-900">Policies</h1>
          <p className="text-sm text-gray-500">All policies ordered by creation date</p>
        </div>
      </div>

      <div className="bg-white border border-gray-200 rounded-lg shadow-sm">
        <div className="px-5 py-4 border-b border-gray-200">
          <input
            type="text"
            placeholder="Filter by name..."
            value={nameFilter}
            onChange={(e) => setNameFilter(e.target.value)}
            className="w-full max-w-xs px-3 py-2 border border-gray-300 rounded text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
          />
        </div>
        <div className="p-5">
          {policiesState.loading ? (
            <div className="text-gray-500 text-sm">Loading policies...</div>
          ) : policiesState.error ? (
            <div className="text-red-600 text-sm">{policiesState.error}</div>
          ) : filteredPolicies.length === 0 ? (
            <div className="text-gray-500 text-sm">No policies found.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-sm">
                <thead>
                  <tr className="bg-gray-50 text-left text-xs font-semibold uppercase text-gray-600">
                    <th className="px-3 py-2 border-b border-gray-200">Name</th>
                    <th className="px-3 py-2 border-b border-gray-200">Versions</th>
                    <th className="px-3 py-2 border-b border-gray-200">Created</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredPolicies.map((policy) => (
                    <tr key={policy.id} className="border-b border-gray-100 hover:bg-gray-50">
                      <td className="px-3 py-2">
                        <Link
                          to={`/policies/${policy.id}`}
                          className="text-blue-600 no-underline hover:underline font-medium"
                        >
                          {policy.name}
                        </Link>
                      </td>
                      <td className="px-3 py-2">
                        <span className="inline-flex items-center px-2 py-1 text-xs rounded bg-gray-100 border border-gray-200">
                          {policy.version_count} version{policy.version_count !== 1 ? 's' : ''}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-gray-600" title={formatDate(policy.created_at)}>
                        {formatRelativeTime(policy.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

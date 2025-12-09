import type { TaskFilters } from './client-types'
import { config } from './api'
import {
  createTaskTasksPost,
  executeQuerySqlQueryPost,
  generateAiQuerySqlGenerateQueryPost,
  getLeaderboardPoliciesV2ForPolicyLeaderboardV2PolicyPolicyVersionIdGet,
  getLeaderboardPoliciesV2ForUserLeaderboardV2UsersMeGet,
  getLeaderboardPoliciesV2LeaderboardV2Get,
  getLeaderboardWithVorLeaderboardV2VorGet,
  getPoliciesStatsPoliciesGet,
  getPolicyVersionsStatsPolicyVersionsGet,
  getPolicyVersionStatsPoliciesVersionsPolicyVersionIdStrGet,
  getTableSchemaSqlTablesTableNameSchemaGet,
  getTaskAttemptsTasksTaskIdAttemptsGet,
  getTasksPaginatedTasksPaginatedGet,
  getTaskTasksTaskIdGet,
  getVersionsForPolicyStatsPoliciesPolicyIdVersionsGet,
  listTablesSqlTablesGet,
  queryEpisodesStatsEpisodesQueryPost,
  whoamiWhoamiGet,
  type EpisodeQueryRequest,
  type EpisodeQueryResponse,
  type EvalTaskRow,
  type LeaderboardPoliciesResponse,
  type PaginatedTasksResponse,
  type PoliciesResponse,
  type PolicyVersionsResponse,
  type PolicyVersionWithName,
  type PublicPolicyVersionRow,
  type SqlQueryRequest,
  type SqlQueryResponse,
  type TableInfo,
  type TableSchema,
  type TaskAttemptsResponse,
  type TaskCreateRequest,
  type WhoAmIResponse,
} from './api'

async function unwrap<T>(result: { data?: T; error?: unknown }): Promise<T> {
  if (result.error !== undefined) {
    throw new Error(typeof result.error === 'string' ? result.error : JSON.stringify(result.error))
  }
  return result.data as T
}

export class Repo {
  constructor(_baseUrl?: string) {}

  async whoami(): Promise<WhoAmIResponse> {
    return unwrap(await whoamiWhoamiGet())
  }

  async listTables(): Promise<TableInfo[]> {
    return unwrap(await listTablesSqlTablesGet())
  }

  async getTableSchema(tableName: string): Promise<TableSchema> {
    return unwrap(await getTableSchemaSqlTablesTableNameSchemaGet({ path: { table_name: tableName } }))
  }

  async executeQuery(request: SqlQueryRequest): Promise<SqlQueryResponse> {
    return unwrap(await executeQuerySqlQueryPost({ body: request }))
  }

  async generateAIQuery(description: string): Promise<{ query: string }> {
    return unwrap(await generateAiQuerySqlGenerateQueryPost({ body: { description } }))
  }

  async createEvalTask(request: TaskCreateRequest): Promise<EvalTaskRow> {
    return unwrap(await createTaskTasksPost({ body: request }))
  }

  async getEvalTasksPaginated(
    page: number,
    pageSize: number,
    filters: TaskFilters
  ): Promise<PaginatedTasksResponse> {
    return unwrap(
      await getTasksPaginatedTasksPaginatedGet({
        query: {
          page,
          page_size: pageSize,
          command: filters.command?.trim() || undefined,
          user_id: filters.user_id?.trim() || undefined,
          status: filters.status?.trim() || undefined,
          assignee: filters.assignee?.trim() || undefined,
          created_at: filters.created_at?.trim() || undefined,
          assigned_at: filters.assigned_at?.trim() || undefined,
        },
      })
    )
  }

  async getEvalTask(taskId: number): Promise<EvalTaskRow> {
    return unwrap(await getTaskTasksTaskIdGet({ path: { task_id: taskId } }))
  }

  async getTaskAttempts(taskId: number): Promise<TaskAttemptsResponse> {
    return unwrap(await getTaskAttemptsTasksTaskIdAttemptsGet({ path: { task_id: taskId } }))
  }

  getTaskLogUrl(taskId: number, logType: 'output'): string {
    return `${config.apiBaseUrl}/tasks/${taskId}/logs/${logType}`
  }

  async getPublicLeaderboard(): Promise<LeaderboardPoliciesResponse> {
    return unwrap(await getLeaderboardPoliciesV2LeaderboardV2Get())
  }

  async getPublicLeaderboardWithVor(): Promise<LeaderboardPoliciesResponse> {
    return unwrap(await getLeaderboardWithVorLeaderboardV2VorGet())
  }

  async getPersonalLeaderboard(): Promise<LeaderboardPoliciesResponse> {
    return unwrap(await getLeaderboardPoliciesV2ForUserLeaderboardV2UsersMeGet())
  }

  async getLeaderboardPolicy(policyVersionId: string): Promise<LeaderboardPoliciesResponse> {
    return unwrap(
      await getLeaderboardPoliciesV2ForPolicyLeaderboardV2PolicyPolicyVersionIdGet({
        path: { policy_version_id: policyVersionId },
      })
    )
  }

  async getPolicyVersion(policyVersionId: string): Promise<PolicyVersionWithName> {
    return unwrap(
      await getPolicyVersionStatsPoliciesVersionsPolicyVersionIdStrGet({
        path: { policy_version_id_str: policyVersionId },
      })
    )
  }

  async getPolicyVersionsBatch(policyVersionIds: string[]): Promise<PublicPolicyVersionRow[]> {
    const chunkSize = 10
    const results: PublicPolicyVersionRow[] = []

    for (let i = 0; i < policyVersionIds.length; i += chunkSize) {
      const chunk = policyVersionIds.slice(i, i + chunkSize)
      const response = await unwrap(
        await getPolicyVersionsStatsPolicyVersionsGet({
          query: { policy_version_ids: chunk, limit: chunk.length },
        })
      )
      results.push(...response.entries)
    }

    return results
  }

  async queryEpisodes(request: EpisodeQueryRequest): Promise<EpisodeQueryResponse> {
    return unwrap(await queryEpisodesStatsEpisodesQueryPost({ body: request }))
  }

  async getPolicies(params?: {
    name_exact?: string
    name_fuzzy?: string
    limit?: number
    offset?: number
  }): Promise<PoliciesResponse> {
    return unwrap(await getPoliciesStatsPoliciesGet({ query: params }))
  }

  async getPolicyVersions(params?: {
    name_exact?: string
    name_fuzzy?: string
    limit?: number
    offset?: number
  }): Promise<PolicyVersionsResponse> {
    return unwrap(await getPolicyVersionsStatsPolicyVersionsGet({ query: params }))
  }

  async getVersionsForPolicy(
    policyId: string,
    params?: { limit?: number; offset?: number }
  ): Promise<PolicyVersionsResponse> {
    return unwrap(
      await getVersionsForPolicyStatsPoliciesPolicyIdVersionsGet({
        path: { policy_id: policyId },
        query: params,
      })
    )
  }
}

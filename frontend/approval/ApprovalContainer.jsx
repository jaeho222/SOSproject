import { useEffect, useState } from 'react'
import ApprovalPage from './ApprovalPage.jsx'
import { API_BASE as SERVER_BASE } from '../src/api.js'

const API_BASE = `${SERVER_BASE}/api`

export default function ApprovalContainer() {
  const [approval, setApproval] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const approvalId = new URLSearchParams(
    window.location.search
  ).get('id')

  useEffect(() => {
    let cancelled = false

    async function loadApproval() {
      setLoading(true)
      setError('')

      try {
        const path = approvalId
          ? `${API_BASE}/approvals/${encodeURIComponent(approvalId)}`
          : `${API_BASE}/approvals`

        const response = await fetch(path)

        if (!response.ok) {
          throw new Error(`조회 실패 (${response.status})`)
        }

        const data = await response.json()
        const result = approvalId
          ? data
          : data.find((item) => item.status === 'pending') ?? data[0]

        if (!result) {
          throw new Error('등록된 결재 데이터가 없습니다.')
        }

        if (!cancelled) {
          setApproval(result)
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message)
        }
      } finally {
        if (!cancelled) {
          setLoading(false)
        }
      }
    }

    loadApproval()

    return () => {
      cancelled = true
    }
  }, [approvalId])

  const handleDecision = async ({ approvalId, action, comment }) => {
    const reviewerId = window.prompt('결재자 ID를 입력하세요.')

    if (!reviewerId?.trim()) {
      throw new Error('결재자 ID가 필요합니다.')
    }

    const response = await fetch(
      `${API_BASE}/approvals/${encodeURIComponent(approvalId)}/decision`,
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          action,
          reviewer_id: reviewerId.trim(),
          comment,
        }),
      }
    )

    if (!response.ok) {
      const detail = await response.json().catch(() => ({}))
      throw new Error(
        typeof detail.detail === 'string'
          ? detail.detail
          : `결재 처리 실패 (${response.status})`
      )
    }

    const updated = await response.json()
    setApproval(updated)
  }

  if (loading) {
    return <main className="approval-page">결재 데이터를 불러오는 중...</main>
  }

  if (error) {
    return <main className="approval-page">오류: {error}</main>
  }

  return (
    <ApprovalPage
      approval={approval}
      onDecision={handleDecision}
    />
  )
}

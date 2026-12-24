import { lazy, Suspense, useEffect, useState } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router'
import { useAuth } from './auth/context'
import { LOGIN_PATH, returnPathFrom, returnStateFor } from './auth/returnPath'
import { BouncingDotsLoader } from './components/BouncingDotsLoader'
import { ServerUnreachable } from './components/ServerUnreachable'
import { LandingPage, type Destination } from './pages/LandingPage'

const loadWorkspace = () => import('./pages/Workspace')
const Workspace = lazy(async () => ({ default: (await loadWorkspace()).Workspace }))
const GroupPage = lazy(async () => ({ default: (await import('./pages/GroupPage')).GroupPage }))
const TestPaymentPage = lazy(async () => ({ default: (await import('./pages/TestPaymentPage')).TestPaymentPage }))

function usePreloadedWorkspace() {
  useEffect(() => {
    loadWorkspace().catch(() => undefined)
  }, [])
}

function SessionLoader() {
  return (
    <div className="flex min-h-dvh items-center justify-center p-8">
      <BouncingDotsLoader />
    </div>
  )
}

function ProtectedApp() {
  const { token, loading, unreachable, retry, logout } = useAuth()
  const location = useLocation()
  usePreloadedWorkspace()
  if (loading) {
    return <SessionLoader />
  }
  if (unreachable) {
    return <ServerUnreachable onRetry={retry} onSignOut={logout} />
  }
  return token ? <Workspace token={token} /> : <Navigate to={LOGIN_PATH} replace state={returnStateFor(location)} />
}

function Login() {
  const { token, loading, unreachable, retry, logout } = useAuth()
  const { state } = useLocation()
  const [destination, setDestination] = useState<Destination | null>(null)
  usePreloadedWorkspace()
  if (loading) {
    return <SessionLoader />
  }
  if (unreachable) {
    return <ServerUnreachable onRetry={retry} onSignOut={logout} />
  }
  return token ? (
    <Navigate to={destination?.path ?? returnPathFrom(state)} replace state={destination?.state} />
  ) : (
    <LandingPage onDestination={setDestination} />
  )
}

export default function App() {
  return (
    <Suspense fallback={<SessionLoader />}>
      <Routes>
        <Route path="/g/:code" element={<GroupPage />} />
        <Route path="/pay/:reference" element={<TestPaymentPage />} />
        <Route path={LOGIN_PATH} element={<Login />} />
        <Route path="*" element={<ProtectedApp />} />
      </Routes>
    </Suspense>
  )
}

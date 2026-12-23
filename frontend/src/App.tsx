import { useState } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router'
import { useAuth } from './auth/context'
import { LOGIN_PATH, returnPathFrom, returnStateFor } from './auth/returnPath'
import { BouncingDotsLoader } from './components/BouncingDotsLoader'
import { GroupPage } from './pages/GroupPage'
import { LandingPage, type Destination } from './pages/LandingPage'
import { TestPaymentPage } from './pages/TestPaymentPage'
import { Workspace } from './pages/Workspace'

function SessionLoader() {
  return (
    <div className="flex min-h-dvh items-center justify-center p-8">
      <BouncingDotsLoader />
    </div>
  )
}

function ProtectedApp() {
  const { token, loading } = useAuth()
  const location = useLocation()
  if (loading) {
    return <SessionLoader />
  }
  return token ? <Workspace token={token} /> : <Navigate to={LOGIN_PATH} replace state={returnStateFor(location)} />
}

function Login() {
  const { token, loading } = useAuth()
  const { state } = useLocation()
  const [destination, setDestination] = useState<Destination | null>(null)
  if (loading) {
    return <SessionLoader />
  }
  return token ? (
    <Navigate to={destination?.path ?? returnPathFrom(state)} replace state={destination?.state} />
  ) : (
    <LandingPage onDestination={setDestination} />
  )
}

export default function App() {
  return (
    <Routes>
      <Route path="/g/:code" element={<GroupPage />} />
      <Route path="/pay/:reference" element={<TestPaymentPage />} />
      <Route path={LOGIN_PATH} element={<Login />} />
      <Route path="*" element={<ProtectedApp />} />
    </Routes>
  )
}

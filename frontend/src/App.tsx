import { Route, Routes } from 'react-router'
import { useAuth } from './auth/context'
import { AuthPage } from './pages/AuthPage'
import { GroupPage } from './pages/GroupPage'
import { Workspace } from './pages/Workspace'

function Home() {
  const { token, loading } = useAuth()
  if (loading) {
    return <p className="p-8 font-mono text-xs uppercase tracking-[0.2em] text-faint">Loading…</p>
  }
  return token ? <Workspace token={token} /> : <AuthPage />
}

export default function App() {
  return (
    <Routes>
      <Route path="/g/:code" element={<GroupPage />} />
      <Route path="*" element={<Home />} />
    </Routes>
  )
}

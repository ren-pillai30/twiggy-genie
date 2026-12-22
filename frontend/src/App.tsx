import { Route, Routes } from 'react-router'
import { useAuth } from './auth/context'
import { AuthPage } from './pages/AuthPage'
import { GroupPage } from './pages/GroupPage'
import { Workspace } from './pages/Workspace'

function Home() {
  const { token, loading } = useAuth()
  if (loading) {
    return (
      <div className="flex min-h-full items-center justify-center p-8">
        <span className="h-8 w-8 animate-spin rounded-full border-[3px] border-strip border-t-brand" role="status" aria-label="Loading" />
      </div>
    )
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

import { Route, Routes } from 'react-router'
import { useAuth } from './auth/context'
import { BouncingDotsLoader } from './components/BouncingDotsLoader'
import { AuthPage } from './pages/AuthPage'
import { GroupPage } from './pages/GroupPage'
import { TestPaymentPage } from './pages/TestPaymentPage'
import { Workspace } from './pages/Workspace'

function Home() {
  const { token, loading } = useAuth()
  if (loading) {
    return (
      <div className="flex min-h-dvh items-center justify-center p-8">
        <BouncingDotsLoader />
      </div>
    )
  }
  return token ? <Workspace token={token} /> : <AuthPage />
}

export default function App() {
  return (
    <Routes>
      <Route path="/g/:code" element={<GroupPage />} />
      <Route path="/pay/:reference" element={<TestPaymentPage />} />
      <Route path="*" element={<Home />} />
    </Routes>
  )
}

import { Link, Navigate, NavLink, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from './auth.jsx'
import Login from './pages/Login.jsx'
import AdminLogin from './pages/AdminLogin.jsx'
import TechHome from './pages/TechHome.jsx'
import AdminDashboard from './pages/AdminDashboard.jsx'
import AdminUsers from './pages/AdminUsers.jsx'
import Attempt from './pages/Attempt.jsx'
import AdminScenarios from './pages/AdminScenarios.jsx'
import ScenarioEditor from './pages/ScenarioEditor.jsx'
import AdminAttempts from './pages/AdminAttempts.jsx'
import AttemptReview from './pages/AttemptReview.jsx'
import AdminTechnicians from './pages/AdminTechnicians.jsx'
import AdminSettings from './pages/AdminSettings.jsx'
import ShiftHome from './pages/ShiftHome.jsx'
import Shift from './pages/Shift.jsx'
import AdminShifts from './pages/AdminShifts.jsx'
import AdminModes from './pages/AdminModes.jsx'
import AdminWork from './pages/AdminWork.jsx'
import AdminTraining from './pages/AdminTraining.jsx'
import AdminPerformance from './pages/AdminPerformance.jsx'

function Shell({ children }) {
  const { user, logout } = useAuth()
  return (
    <div className="app">
      <header className="top">
        <Link to="/" className="brand">Linux Training</Link>
        {user && (
          <nav>
            {user.role === 'admin' ? (
              <>
                <NavLink to="/admin" end>Dashboard</NavLink>
                <NavLink to="/admin/shifts">Shifts</NavLink>
                <NavLink to="/admin/work">Reviews</NavLink>
                <NavLink to="/admin/performance">Performance</NavLink>
                <NavLink to="/admin/modes">Modes</NavLink>
                <NavLink to="/admin/training">Training</NavLink>
                <NavLink to="/admin/attempts">Attempts</NavLink>
                <NavLink to="/admin/scenarios">Scenarios</NavLink>
                <NavLink to="/admin/technicians">Technicians</NavLink>
                <NavLink to="/admin/users">Users</NavLink>
                <NavLink to="/admin/settings">Settings</NavLink>
              </>
            ) : (
              <>
                <NavLink to="/" end>Shifts</NavLink>
                <NavLink to="/scenarios">Practice labs</NavLink>
              </>
            )}
            <span className="who">{user.full_name || user.username}{user.role === 'admin' ? ' (admin)' : ''}</span>
            <button className="link" onClick={logout}>Log out</button>
          </nav>
        )}
      </header>
      <main>{children}</main>
    </div>
  )
}

function Guard({ role, children }) {
  const { user } = useAuth()
  if (user === undefined) return <p className="muted">Loading…</p>
  if (!user) return <Navigate to={role === 'admin' ? '/admin/login' : '/login'} replace />
  if (role && user.role !== role) return <Navigate to="/" replace />
  return children
}

function Home() {
  const { user } = useAuth()
  if (user === undefined) return <p className="muted">Loading…</p>
  if (!user) return <Navigate to="/login" replace />
  return user.role === 'admin' ? <Navigate to="/admin" replace /> : <ShiftHome />
}

export default function App() {
  return (
    <AuthProvider>
      <Shell>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/admin/login" element={<AdminLogin />} />
          <Route path="/" element={<Home />} />
          <Route path="/scenarios" element={<Guard role="technician"><TechHome /></Guard>} />
          <Route path="/shifts/:id" element={<Guard><Shift /></Guard>} />
          <Route path="/shifts/:id/:view" element={<Guard><Shift /></Guard>} />
          <Route path="/shifts/:id/:view/:item" element={<Guard><Shift /></Guard>} />
          <Route path="/admin/shifts" element={<Guard role="admin"><AdminShifts /></Guard>} />
          <Route path="/admin/work" element={<Guard role="admin"><AdminWork /></Guard>} />
          <Route path="/admin/training" element={<Guard role="admin"><AdminTraining /></Guard>} />
          <Route path="/admin/modes" element={<Guard role="admin"><AdminModes /></Guard>} />
          <Route path="/admin/performance" element={<Guard role="admin"><AdminPerformance /></Guard>} />
          <Route path="/attempts/:id" element={<Guard><Attempt /></Guard>} />
          <Route path="/admin" element={<Guard role="admin"><AdminDashboard /></Guard>} />
          <Route path="/admin/scenarios" element={<Guard role="admin"><AdminScenarios /></Guard>} />
          <Route path="/admin/scenarios/new" element={<Guard role="admin"><ScenarioEditor /></Guard>} />
          <Route path="/admin/scenarios/:id" element={<Guard role="admin"><ScenarioEditor /></Guard>} />
          <Route path="/admin/attempts" element={<Guard role="admin"><AdminAttempts /></Guard>} />
          <Route path="/admin/attempts/:id" element={<Guard role="admin"><AttemptReview /></Guard>} />
          <Route path="/admin/technicians" element={<Guard role="admin"><AdminTechnicians /></Guard>} />
          <Route path="/admin/settings" element={<Guard role="admin"><AdminSettings /></Guard>} />
          <Route path="/admin/users" element={<Guard role="admin"><AdminUsers /></Guard>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Shell>
    </AuthProvider>
  )
}

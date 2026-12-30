import { Navigate, Route, Routes } from 'react-router-dom'

import { Layout } from './components/Layout'
import { CreateGroup } from './pages/CreateGroup'
import { CreateTrip } from './pages/CreateTrip'
import { Dashboard } from './pages/Dashboard'
import { ForgotPassword } from './pages/ForgotPassword'
import { Group } from './pages/Group'
import { Invitation } from './pages/Invitation'
import { Login } from './pages/Login'
import { NotFound } from './pages/NotFound'
import { Profile } from './pages/Profile'
import { Register } from './pages/Register'
import { ResetPassword } from './pages/ResetPassword'
import { Approval } from './pages/trip/Approval'
import { Itinerary } from './pages/trip/Itinerary'
import { Negotiation } from './pages/trip/Negotiation'
import { Results } from './pages/trip/Results'
import { TripLayout } from './pages/trip/TripLayout'
import { TripMembers } from './pages/trip/TripMembers'

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/invite" element={<Invitation />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      {/* Layout sends visitors who are not logged in to the login page. */}
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="profile" element={<Profile />} />
        <Route path="groups/new" element={<CreateGroup />} />
        <Route path="groups/:groupId" element={<Group />} />
        <Route path="groups/:groupId/trips/new" element={<CreateTrip />} />
        <Route path="trips/:tripId" element={<TripLayout />}>
          <Route index element={<Navigate to="members" replace />} />
          <Route path="members" element={<TripMembers />} />
          <Route path="negotiation" element={<Negotiation />} />
          <Route path="results" element={<Results />} />
          <Route path="itinerary" element={<Itinerary />} />
          <Route path="approval" element={<Approval />} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}

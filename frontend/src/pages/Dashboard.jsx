import { Link } from 'react-router-dom'

import { Empty, Loading, Problem } from '../components/Feedback'
import { TripList } from '../components/TripList'
import { useApi } from '../hooks/useApi'

export function Dashboard() {
  const groups = useApi('/groups')
  const preferences = useApi('/me/preferences')

  return (
    <>
      <div className="page-head">
        <h1>Your trips</h1>
        <Link to="/groups/new" className="button">
          Create group
        </Link>
      </div>
      {preferences.data?.length === 0 && (
        <p className="notice">
          Your agent does not know you yet. <Link to="/profile">Tell it what you like</Link>
        </p>
      )}
      <Problem error={groups.error} />
      {groups.loading && <Loading />}
      {groups.data?.length === 0 && (
        <Empty title="Start with a group">
          <p>Create a group and add your friends, or ask a friend to add you by email.</p>
        </Empty>
      )}
      {groups.data?.map((group) => (
        <GroupTrips key={group.id} group={group} />
      ))}
    </>
  )
}

function GroupTrips({ group }) {
  const trips = useApi(`/groups/${group.id}/trips`)
  return (
    <section>
      <div className="section-head">
        <h2>
          <Link to={`/groups/${group.id}`}>{group.name}</Link>
        </h2>
        <Link to={`/groups/${group.id}/trips/new`}>Plan a trip</Link>
      </div>
      <Problem error={trips.error} />
      {trips.loading && <Loading />}
      {trips.data && <TripList trips={trips.data} />}
    </section>
  )
}

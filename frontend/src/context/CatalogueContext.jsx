import { createContext, use, useMemo } from 'react'

import { Loading, Problem } from '../components/Feedback'
import { useApi } from '../hooks/useApi'
import { buildLookup } from '../lib/catalogue'

const CatalogueContext = createContext(null)
export const useCatalogue = () => use(CatalogueContext)

/** The API answers with IDs such as "goa-scuba". This turns them into names everywhere. */
export function CatalogueProvider({ children }) {
  const { data, error } = useApi('/catalogue')
  const lookup = useMemo(() => data && buildLookup(data), [data])
  if (error && !lookup) return <Problem error={error} />
  if (!lookup) return <Loading />
  return <CatalogueContext value={lookup}>{children}</CatalogueContext>
}

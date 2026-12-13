// The parts again, plus the one thing that needs the app around it: reading the state anew.
import { createContext, useContext } from 'react'
export * from './ui'

export const ReloadContext = createContext<() => Promise<void>>(async () => {})
export const useReload = () => useContext(ReloadContext)

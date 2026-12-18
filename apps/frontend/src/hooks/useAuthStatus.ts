import { useAppSelector } from '../app/hooks'

// The login state, computed straight from the Redux store. The user is there
// synchronously (loaded from localStorage at start), so there is nothing to wait for.
export const useAuthStatus = () => {
  const { user } = useAppSelector((state) => state.auth)

  return { loggedIn: Boolean(user), checkingStatus: false }
}

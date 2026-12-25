export interface SedUserProfile {
  id: string;
  login: string;
  full_name: string;
  display_name: string;
  initials: string;
  email: string;
  department_id: string;
  department_name: string;
  post_name: string;
  org_id: string;
}

export interface AuthState {
  authenticated: boolean;
  user: SedUserProfile | null;
  sed_base_url: string;
}

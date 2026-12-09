/**
 * The Sales & promotions reads and the one save (DECISIONS.md D34).
 *
 * The save's response is the whole view RE-READ by the server after its commit, and it is
 * seeded into the cache as-is, so the screen draws what is stored. The history is invalidated
 * rather than patched: a new row's id and timestamp are the server's to say.
 */

import {
  useMutation,
  useQuery,
  useQueryClient,
  type UseMutationResult,
  type UseQueryResult,
} from "@tanstack/react-query";

import {
  getCommerce,
  getCommerceHistory,
  setCommerce,
  type CommerceConfig,
  type CommerceHistory,
  type SetCommerceRequest,
} from "@/api/commerce";
import {
  PRIVILEGED_WRITE,
  SUBJECT_READ,
  unwrap,
  type AdminQueryError,
} from "@/lib/adminQuery";

export const commerceKeys = {
  all: ["config", "commerce"] as const,
  config: () => ["config", "commerce", "settings"] as const,
  history: () => ["config", "commerce", "history"] as const,
} as const;

export function useCommerce(): UseQueryResult<CommerceConfig, AdminQueryError> {
  return useQuery<CommerceConfig, AdminQueryError>({
    queryKey: commerceKeys.config(),
    queryFn: ({ signal }) => unwrap(getCommerce(signal)),
    ...SUBJECT_READ,
  });
}

export function useCommerceHistory(): UseQueryResult<CommerceHistory, AdminQueryError> {
  return useQuery<CommerceHistory, AdminQueryError>({
    queryKey: commerceKeys.history(),
    queryFn: ({ signal }) => unwrap(getCommerceHistory(signal)),
    ...SUBJECT_READ,
  });
}

export function useSetCommerce(): UseMutationResult<
  CommerceConfig,
  AdminQueryError,
  SetCommerceRequest
> {
  const queryClient = useQueryClient();
  return useMutation<CommerceConfig, AdminQueryError, SetCommerceRequest>({
    mutationFn: (payload) => unwrap(setCommerce(payload)),
    onSuccess: (result) => {
      queryClient.setQueryData<CommerceConfig>(commerceKeys.config(), result);
      void queryClient.invalidateQueries({ queryKey: commerceKeys.history() });
    },
    ...PRIVILEGED_WRITE,
  });
}

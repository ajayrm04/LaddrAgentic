import { useQuery } from '@tanstack/react-query';
import api from '../api';

export interface LlmProvider {
  id: string;
  label: string;
  configured: boolean;
  default_model: string;
  models: string[];
  notes?: string | null;
  env_keys?: string[];
}

export interface LlmProvidersResponse {
  providers: LlmProvider[];
  default: {
    backend: string | null;
    model: string | null;
  };
}

export const useLlmProviders = () => {
  return useQuery({
    queryKey: ['llm', 'providers'],
    queryFn: async () => {
      const { data } = await api.get<LlmProvidersResponse>('/api/llm/providers');
      return data;
    },
    staleTime: 60_000,
    refetchOnWindowFocus: true,
  });
};

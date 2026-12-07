import { Server, Database, Zap, ExternalLink, Cpu } from 'lucide-react';
import { useHealth } from '../lib/queries/health';
import { useLlmProviders } from '../lib/queries/llm';
import { getApiDocsUrl } from '../lib/config';
import { PageHeader, Card, CardHeader, CardBody, Skeleton, Badge } from '../components/ui';

export default function Settings() {
  const { data: health, isLoading } = useHealth();
  const { data: llmData, isLoading: llmLoading } = useLlmProviders();

  const rows = [
    { icon: Server, label: 'Version', value: health?.version || 'Unknown' },
    { icon: Database, label: 'Database', value: health?.components?.database || 'Unknown' },
    { icon: Zap, label: 'Storage', value: health?.components?.storage || 'Unknown' },
    { icon: Server, label: 'Message Bus', value: health?.components?.message_bus || 'Unknown' },
  ];

  const links = [
    { title: 'API Documentation', desc: 'FastAPI interactive docs', href: getApiDocsUrl() },
    { title: 'MinIO Console', desc: 'Storage management', href: 'http://localhost:9001' },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings"
        description="System information and service endpoints for this Laddr instance."
      />

      <Card>
        <CardHeader
          icon={<Server className="h-4 w-4" />}
          title="System Information"
          subtitle="Read-only status reported by the API server."
        />
        <CardBody className="space-y-1">
          {isLoading ? (
            <div className="space-y-3">
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton key={i} className="h-9" />
              ))}
            </div>
          ) : (
            rows.map(({ icon: Icon, label, value }, i) => (
              <div
                key={label}
                className={`flex items-center justify-between gap-4 rounded-md px-3 py-2.5 transition-colors hover:bg-surface-raised ${
                  i < rows.length - 1 ? 'border-b border-line-subtle' : ''
                }`}
              >
                <div className="flex items-center gap-3">
                  <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-surface-overlay text-ink-subtle">
                    <Icon className="h-4 w-4" />
                  </span>
                  <span className="text-sm text-ink-muted">{label}</span>
                </div>
                <span className="font-mono text-sm text-ink">{value}</span>
              </div>
            ))
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader
          icon={<Cpu className="h-4 w-4" />}
          title="LLM Providers"
          subtitle="Providers available to Playground runs. Keys stay on the server."
        />
        <CardBody className="space-y-1">
          {llmLoading ? (
            <div className="space-y-3">
              {Array.from({ length: 3 }).map((_, i) => (
                <Skeleton key={i} className="h-12" />
              ))}
            </div>
          ) : (
            <>
              {(llmData?.providers ?? []).map((provider, i, list) => (
                <div
                  key={provider.id}
                  className={`flex items-center justify-between gap-4 rounded-md px-3 py-2.5 transition-colors hover:bg-surface-raised ${
                    i < list.length - 1 ? 'border-b border-line-subtle' : ''
                  }`}
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-surface-overlay font-mono text-[10px] font-semibold uppercase text-ink-subtle">
                      {provider.id.slice(0, 3)}
                    </span>
                    <div className="min-w-0">
                      <div className="truncate text-sm text-ink-muted">
                        {provider.label}
                      </div>
                      <div className="truncate font-mono text-xs text-ink-faint">
                        {provider.default_model}
                      </div>
                    </div>
                  </div>
                  <Badge tone={provider.configured ? 'success' : 'warning'} dot>
                    {provider.configured ? 'Configured' : 'Missing key'}
                  </Badge>
                </div>
              ))}
              {llmData?.default?.backend && (
                <div className="border-t border-line-subtle pt-3 text-xs text-ink-faint">
                  Server default:{' '}
                  <span className="font-mono text-ink-muted">
                    {llmData.default.backend}
                  </span>
                  {llmData.default.model ? (
                    <>
                      {' · '}
                      <span className="font-mono text-ink-muted">
                        {llmData.default.model}
                      </span>
                    </>
                  ) : null}
                </div>
              )}
            </>
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader
          icon={<ExternalLink className="h-4 w-4" />}
          title="Service Links"
          subtitle="Open these in a new tab."
        />
        <CardBody>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {links.map((link) => (
              <a
                key={link.title}
                href={link.href}
                target="_blank"
                rel="noopener noreferrer"
                className="group flex items-center justify-between gap-3 rounded-lg border border-line bg-surface-raised
                  p-4 transition-all duration-150 hover:border-primary-400/40 hover:bg-surface-overlay
                  focus-visible:ring-2 focus-visible:ring-primary-400/50"
              >
                <div className="min-w-0">
                  <h3 className="text-sm font-semibold text-ink">{link.title}</h3>
                  <p className="mt-0.5 text-xs text-ink-subtle">{link.desc}</p>
                </div>
                <ExternalLink className="h-4 w-4 shrink-0 text-ink-faint transition-colors group-hover:text-primary-400" />
              </a>
            ))}
          </div>
        </CardBody>
      </Card>
    </div>
  );
}

# Status

Last updated: 2026-07-10

## Validated

- **Application logic** — the Flask app was tested directly against the
  provided sample CSV (751 rows): upload, parse, per-row display, history
  listing, and individual history-item retrieval all confirmed working.
  A bug in S3-upload error handling was found and fixed during testing (an
  uncaught credentials error could 500 the upload endpoint; it now degrades
  gracefully and surfaces the error to the user instead).
- **Configuration syntax** — all Kubernetes/Helm/kOps YAML and JSON files
  parse and lint cleanly.
- **Architecture** — reviewed and diagrammed; see `docs/architecture.md`.

## Not yet validated against a live AWS environment

The Kubernetes cluster provisioning (`kops/`) has been authored and
reviewed, but **has not yet completed a successful end-to-end run** in the
target AWS account. Provisioning surfaced several account-specific issues
that were fixed as they came up:

- An etcd instance-group naming mismatch (fixed).
- Node groups reporting 0/desired instances (in progress — likely NAT
  gateway or IAM related, being investigated).
- SSH key configuration error — `sshKeyName` was incorrectly placed at the
  InstanceGroup level instead of the Cluster level (fixed).
- Control-plane nodes currently show `kube-apiserver`,
  `kube-controller-manager`, and `kube-scheduler` as missing — under
  active investigation, most likely a NAT gateway / S3 connectivity issue
  preventing masters in private subnets from fetching their boot config.

**Recommendation:** run a full `kops update cluster --yes` +
`kops validate cluster` cycle in your AWS account before treating this as
production-ready. Infrastructure-as-code of this kind is very sensitive to
account-specific details (existing VPCs, IAM boundaries, key pairs, service
quotas) that can't be fully verified outside your environment.

## Not yet built

- CI/CD pipeline (build/push images, deploy on merge) — not in scope for
  this package unless requested.
- Monitoring/alerting/log aggregation — not included; recommend
  CloudWatch Container Insights or a Prometheus/Grafana stack as a
  follow-up.
- TLS/HTTPS termination — the Service is currently ClusterIP; needs an
  Ingress + certificate (ACM or cert-manager) for public HTTPS exposure.

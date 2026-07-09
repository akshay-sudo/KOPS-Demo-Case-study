# Architecture

![Architecture diagram](architecture.svg)

## Overview

The stack is a single-region (us-east-1) Kubernetes cluster on AWS, provisioned
with kOps, running a small CSV-processing web application behind Nginx, with
Helm for packaging, Ansible for application-level config, and S3 (with a
Glacier lifecycle) for archival storage.

## Cluster (kOps)

- Cluster name `kops.k8s.local` — because it ends in `.k8s.local`, kOps uses
  **gossip DNS** automatically. No Route53 hosted zone (public or private) is
  involved in cluster discovery at all.
- State store: `s3://kops-project-s3`.
- Topology: private subnets for masters/nodes across 3 AZs
  (`us-east-1a/b/c`), utility subnets for the bastion and NAT, and a public
  Network Load Balancer for API + application ingress.
- Control plane: 3 `master-*` InstanceGroups, one etcd member per AZ for both
  the `main` and `events` etcd clusters.
- Bastion: single instance group in the utility subnets, used as the SSH jump
  host (`ssh -J` / ProxyCommand) into the private-subnet nodes, all
  authenticated with the existing `kops_node` key pair.
- Worker nodes — two InstanceGroups, both tagged for Cluster Autoscaler
  discovery:
  - **nodes-ondemand** — steady baseline capacity, on-demand instances,
    min 2 / max 6.
  - **nodes-mixed** — cost-optimized burst capacity using a
    `mixedInstancesPolicy` across several instance types with
    `spotAllocationStrategy: capacity-optimized`, min 2 / max 10. Tainted
    `PreferNoSchedule` so it's used opportunistically rather than required.

## Cluster Autoscaler

Deployed via the upstream `autoscaler/cluster-autoscaler` Helm chart. Both
node InstanceGroups are tagged with
`k8s.io/cluster-autoscaler/enabled=true` and
`k8s.io/cluster-autoscaler/kops.k8s.local=true` at the ASG level, so the
autoscaler auto-discovers and scales both groups without a hardcoded ASG
list. IAM permissions are scoped to ASGs carrying that cluster tag
(`cluster-autoscaler/iam-policy.json`).

## Application

A single Deployment runs two containers per pod:

- **nginx** — serves static assets (`/static/css`, `/static/js`) and reverse
  proxies everything else to the app container on `127.0.0.1:5000`.
- **app** (Flask/Gunicorn) — parses uploaded CSVs, prints row content to the
  browser, keeps a small JSON-backed history of previously processed files,
  and uploads the original file to S3 after processing.

**Static file sharing without NFS:** an `initContainer` copies the app
image's `static/` folder into a Kubernetes `emptyDir` volume that both
containers mount — nginx read-only, the init container read-write once at
pod start. This satisfies "shared storage, not NFS" using only
pod-local disk, no external filesystem.

Exposure: a `Service` (ClusterIP by default, swap to `LoadBalancer`/Ingress
for real traffic) fronts the pods on port 80 → container port 8080 (nginx).

Scaling: a `HorizontalPodAutoscaler` targets 65% CPU / 75% memory
utilization, min 2 / max 8 replicas by default (tunable per environment via
Helm values files).

## Storage (S3 + Glacier)

Bucket `soh-csv-processed` stores every uploaded CSV under `processed/`:

- Versioning + SSE-S3 encryption enabled, all public access blocked, and a
  bucket policy denying non-TLS requests.
- Lifecycle: `Standard` → `Standard-IA` at 30 days → `Glacier` at 90 days,
  with abandoned multipart uploads cleaned up after 7 days.

## Config management split

- **Helm** owns the *shape* of the Kubernetes objects — Deployment, Service,
  HPA, ServiceAccount — and is reused across environments via
  `values-dev.yaml` / `values-prod.yaml`.
- **Ansible** owns application-level config *values* (S3 bucket/prefix,
  preview limits, nginx tuning) as data in `group_vars`/env files, rendered
  into ConfigMaps and applied independently of a Helm release — useful for
  config changes that shouldn't require a full chart upgrade.

## CI/CD & registries

- Application and infra code live in GitHub (this repo).
- Container images (`app`, `nginx`) are pushed to Docker Hub.
- `kops`, `helm`, and `ansible` are all driven from the same repo, so
  standing up a new environment is: create/adjust InstanceGroups → deploy the
  chart with the right values file → run the Ansible playbook for that
  environment's app config.

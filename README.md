# KOPS SOH Case Study

Kubernetes-on-AWS case study: kOps cluster with mixed spot/on-demand node
groups and Cluster Autoscaler, a CSV-processing web app (Nginx + Flask)
packaged with Helm, application config managed with Ansible, and S3/Glacier
archival storage.

**New here?** Start with [`EXECUTIVE_SUMMARY.md`](EXECUTIVE_SUMMARY.md) for
a non-technical overview, and [`STATUS.md`](STATUS.md) for exactly what has
and hasn't been validated end-to-end.

See [`docs/architecture.md`](docs/architecture.md) for the full write-up and
diagram.

## Repo layout

```
kops/                   kOps cluster + instance group specs (mixed lifecycle)
cluster-autoscaler/     Helm values + IAM policy for cluster-autoscaler
app/                    Flask web app (CSV upload/parse/history) + Dockerfile
helm/csv-processor/     Helm chart: Deployment (nginx+app), Service, HPA
ansible/                Application config management (ConfigMaps per env)
s3/                     Bucket bootstrap script + Glacier lifecycle policy
docs/                   Architecture doc + diagram
```

## 1. Provision the cluster

```bash
export KOPS_STATE_STORE=s3://kops-project-s3
cd kops
./apply.sh
```

`kops/cluster.yaml` and `kops/instancegroups.yaml` define:
- 3 control-plane nodes across `us-east-1a/b/c`
- 1 bastion (utility subnets)
- `nodes-ondemand` — steady baseline capacity
- `nodes-mixed` — spot-heavy, `mixedInstancesPolicy` across 4 instance types

All nodes authenticate with the existing `kops_node` SSH key pair. Because
the cluster name ends in `.k8s.local`, kOps uses gossip DNS — no Route53
hosted zone (public or private) is required.

## 2. Install Cluster Autoscaler

```bash
helm repo add autoscaler https://kubernetes.github.io/autoscaler
helm install cluster-autoscaler autoscaler/cluster-autoscaler \
  -n kube-system --create-namespace \
  -f cluster-autoscaler/values.yaml
```

Attach `cluster-autoscaler/iam-policy.json` to the node IAM role (already
wired into `kops/cluster.yaml` via `iam.additionalPolicies`).

## 3. Create the S3 bucket

```bash
cd s3
./create-bucket.sh soh-csv-processed us-east-1
```

Sets up versioning, SSE-S3 encryption, blocks public access, and applies the
Standard → Standard-IA (30d) → Glacier (90d) lifecycle.

## 4. Build and push images

```bash
cd app
docker build -t docker.io/<your-dockerhub-user>/soh-csv-app:1.0.0 .
docker push docker.io/<your-dockerhub-user>/soh-csv-app:1.0.0
```

Nginx uses the stock `nginx:1.27-alpine` image — no custom build needed,
config is injected via a ConfigMap.

## 5. Deploy with Helm

```bash
cd helm/csv-processor
helm install csv-processor . \
  --set image.app.repository=docker.io/<your-dockerhub-user>/soh-csv-app \
  --set image.app.tag=1.0.0

# or for a named environment:
helm install csv-processor . -f values-dev.yaml
helm install csv-processor . -f values-prod.yaml
```

```bash
kubectl port-forward svc/csv-processor 8080:80
open http://localhost:8080
```

## 6. Apply application config with Ansible

```bash
cd ansible
ansible-galaxy collection install -r requirements.yml
ansible-playbook -i inventory/hosts.ini playbook.yml \
  -e kubeconfig_path=~/.kube/config

# target prod config values:
ansible-playbook -i inventory/hosts.ini playbook.yml \
  -e @env_prod.yml -e kubeconfig_path=~/.kube/config
```

## Reusing this for a new environment

1. Add a `values-<env>.yaml` under `helm/csv-processor/` with the
   environment's replica counts, S3 bucket/prefix, and resource sizing.
2. Add a matching `env_<env>.yml` under `ansible/` with the same app config
   values.
3. `helm install csv-processor-<env> helm/csv-processor -f values-<env>.yaml`
   then run the Ansible playbook with `-e @env_<env>.yml`.

No template files need to change — only the values/env data files.

## Information we need from you

To move this from "reference package" to a deployed environment in your
account, we need:

1. **AWS account & region** — account ID, target region (this package
   assumes `us-east-1`; update `kops/cluster.yaml` subnets/CIDRs if
   different), and confirmation of any existing VPC you want us to use
   instead of creating a new one.
2. **Networking constraints** — any existing VPC/subnet layout, peering
   requirements, or corporate VPN/Direct Connect we need to integrate with.
3. **Domain/DNS** — if you want the app reachable at a real hostname
   (e.g. `csv.yourcompany.com`) rather than a port-forward, we need the
   domain and access to create DNS records (or a Route53 zone).
4. **SSL/TLS requirement** — whether public HTTPS is required for launch
   (recommended) and whether you have an existing ACM certificate or want
   one issued.
5. **Environments needed** — just prod, or dev/staging/prod? Affects sizing
   and the number of `values-<env>.yaml` files to prepare.
6. **Expected load** — approximate concurrent users / file sizes / upload
   frequency, so we can size instance types, HPA thresholds, and autoscaler
   max limits correctly rather than using the current placeholder defaults.
7. **Data retention & compliance** — how long processed files should stay
   in Standard storage before archival (currently 30/90 day defaults), and
   any regulatory requirements (e.g. data residency, encryption standards)
   that affect the S3 configuration.
8. **Container registry preference** — Docker Hub (as built) or a private
   registry (ECR, GHCR, etc.)?
9. **Access & credentials** — who on your side will hold AWS IAM access,
   and whether you want us to provision a scoped IAM role for ongoing
   management versus a one-time handover.
10. **Support expectations post-handover** — whether you want us on call
    for the initial go-live, or this is a clean handover to your team.

## Sharing this repository

- If this is proprietary client work, keep the GitHub repo **private** and
  invite the client's GitHub users as collaborators rather than making it
  public.
- Before sharing, double-check no real AWS account IDs, bucket names, IPs,
  or credentials are committed — this package uses placeholder names
  (`soh-csv-processed`, `kops-project-s3`) that should be confirmed or
  replaced with the client's actual values.
- Tag a release (e.g. `v1.0.0`) once you're ready to share, so the client
  has a stable reference point separate from ongoing development.

`sshKeyName` is a **Cluster-level** field (`spec.sshKeyName`), not a
per-InstanceGroup field — it's already set correctly in `kops/cluster.yaml`.
If instances still show no key attached:

1. Confirm the EC2 key pair actually exists in AWS under that exact name
   (a local `.pub`/`.pem` file alone is not enough):
   ```bash
   aws ec2 describe-key-pairs --key-names kops_node --region us-east-1
   ```
   If missing, import it: `aws ec2 import-key-pair --key-name kops_node --public-key-material fileb://~/.ssh/kops_node.pub`
2. If you ever ran `kops create secret sshpublickey admin ...`, that creates
   a *separate*, kOps-managed key and can conflict with using an existing
   named key pair. Check for it and remove it if present:
   ```bash
   kops get secrets --name kops.k8s.local
   kops delete secret sshpublickey admin --name kops.k8s.local
   ```
3. Re-apply and roll instances so they pick up the key:
   ```bash
   kops update cluster --name kops.k8s.local --yes
   kops rolling-update cluster --name kops.k8s.local --yes
   ```


# Executive Summary

## What this is

A production-style Kubernetes environment on AWS for running a CSV
processing web application, built to be reproducible across environments
(dev/staging/prod) rather than a one-off setup.

## What's included

| Area | What it does |
|---|---|
| **Cluster infrastructure** | Kubernetes cluster on AWS (via kOps), spread across 3 availability zones for resilience, with capacity that scales automatically based on load |
| **Cost optimization** | Worker capacity mixes on-demand and spot instances, with an autoscaler that adds/removes machines automatically as demand changes |
| **Application** | A web app that accepts CSV uploads, processes them, displays results, and archives files to cloud storage |
| **Storage & archival** | Uploaded files move automatically from active storage to lower-cost archival storage (AWS Glacier) over time |
| **Packaging** | The application is packaged with Helm so the same definition can be deployed identically to dev, staging, or production with only config changes |
| **Configuration management** | Application settings (storage locations, limits, etc.) are managed as versioned data via Ansible, separate from the infrastructure code |
| **Documentation** | Full architecture diagram and technical write-up in `docs/` |

## Status at handover

See [`STATUS.md`](STATUS.md) for exactly what has been validated end-to-end
versus what still needs a live run against your AWS account. In short: the
application logic has been tested directly; the infrastructure automation
(cluster provisioning) is complete and reviewed but should be run once in
your environment before being considered production-ready, since AWS
account-specific details (networking, IAM, existing key pairs) can surface
environment-specific issues on a first run.

## What we need from you to finalize

See the **"Information we need from you"** section in the main
[`README.md`](README.md).

# MLOps Pipeline — Bike Sharing Demand Prediction

An end-to-end MLOps pipeline built on Kubeflow Pipelines, covering model training, evaluation, deployment via GitOps, and continuous monitoring.

---

## Overview

This project implements a production-grade ML pipeline for predicting bike-sharing demand. It serves as a reference for building automated ML workflows on Kubernetes with full observability and GitOps-based deployment.

**Use case:** Regression — predict hourly bike rental counts using the UCI Bike Sharing dataset.

---

## Tech Stack

| Layer | Tool |
|---|---|
| Pipeline orchestration | Kubeflow Pipelines (KFP) v2 |
| Experiment tracking & registry | MLflow |
| Model serving | KServe (MLServer / MLflow runtime) |
| Monitoring & drift detection | Evidently |
| Artifact storage | MinIO (S3-compatible) |
| Metadata store | PostgreSQL |
| GitOps | Gitea + ArgoCD |
| CI/CD | Jenkins |
| ML library | scikit-learn (RandomForest), XGBoost |

---

## Project Structure

```
mlops-pipeline-main/
├── pipeline.py                    # Main training + deployment pipeline
├── monitor_pipeline.py            # Monitoring pipeline
├── Dockerfile
├── Jenkinsfile
├── requirements.txt
├── components/
│   ├── env_component/             # MLflow environment setup
│   ├── data_component/            # Data extraction & preparation
│   ├── train_component/           # Model training
│   ├── evaluate_component/        # Evaluation & MLflow registration
│   ├── deploy_component/          # GitOps-based KServe deployment
│   └── monitor_component/         # Model & data drift monitoring + alerting
├── utils/
│   ├── kfp_deploy.py              # Compile & upload pipeline to KFP
│   ├── kfp_run.py                 # Trigger pipeline run
│   ├── kfp_client_manager.py      # Dex OIDC authentication client
│   └── send_alert.py              # Webhook alerting
├── resources/
│   └── k8s/                       # Kubernetes manifests (secrets, configmaps, SA)
├── mlops_demo/
│   ├── bike_model_api/            # Flask prediction REST API (demo)
│   └── bike_model_app/            # Streamlit UI (demo)
└── docs/                          # Detailed setup and configuration guides
```

---

## Pipelines

### Training Pipeline (`pipeline.py`)

```
env_preparation → data_extraction → data_preparation → model_training → model_evaluation → deploy_model_git
```

| Step | Component | Description |
|---|---|---|
| 1 | `env_preparation` | Creates MLflow experiment and parent run |
| 2 | `data_extraction` | Downloads dataset from S3 |
| 3 | `data_preparation` | Feature engineering, train/test split (80/20) |
| 4 | `model_training` | Trains RandomForest Regressor (100 estimators) |
| 5 | `model_evaluation` | Computes MSE / MAE / R², registers model in MLflow |
| 6 | `deploy_model_git` | Generates KServe `InferenceService` YAML, opens MR on Gitea |

### Monitoring Pipeline (`monitor_pipeline.py`)

```
monitor_model → monitor_data_drift → alert
```

| Step | Component | Description |
|---|---|---|
| 1 | `monitor_model` | Regression quality metrics via Evidently |
| 2 | `monitor_data_drift` | Statistical drift detection per feature (threshold: 70%) |
| 3 | `alert` | Triggers webhook notification and flags retraining |

---

## Key Configuration

### Pipeline Parameters (`pipeline.py`)

| Parameter | Default |
|---|---|
| `mlflow_experiment_name` | `rf-bike-training` |
| `mlflow_tracking_uri` | `http://mlflow.mlflow.svc.cluster.local:5000` |
| `minio_host` | `http://mlflow-minio.mlflow.svc.cluster.local:9000` |
| `mlflow_model_name` | `rf-bike-sharing` |
| `n_estimators` | `100` |
| `test_size` | `0.2` |
| `kserve_namespace` | `kubeflow-user-example-com` |
| `service_name` | `rf-model-predictor` |

### Kubernetes Resources (`resources/k8s/`)

Apply these before running the pipeline:

```bash
kubectl apply -f k8s/pod-default/podDefault.yaml   # KFP token injection
kubectl apply -f k8s/security/kserve-sa.yaml        # KServe service account
kubectl apply -f k8s/secret/s3-cred.yaml            # AWS + GitLab credentials
kubectl apply -f k8s/configmap/s3-cm.yaml           # S3 bucket config
```

`s3-cred.yaml` requires:

```
AWS_ACCESS_KEY_ID
AWS_SECRET_ACCESS_KEY
AWS_REGION
GITLAB_TOKEN
```

---

## Running the Pipeline

### 1. Compile

```bash
python3 pipeline.py
# Output: inference_artifact/rf_training_pipeline.yaml
```

### 2. Deploy to Kubeflow

```bash
python3 utils/kfp_deploy.py \
  --api-url <kubeflow-pipelines-url>/pipeline \
  --dex-username <user> \
  --dex-password <password> \
  --pipeline-path inference_artifact/rf_training_pipeline.yaml \
  --pipeline-name bike-sharing-pipeline \
  --namespace kubeflow-user-example-com
```

### 3. Run

```bash
python3 utils/kfp_run.py \
  --api-url <kubeflow-pipelines-url>/pipeline \
  --dex-username <user> \
  --dex-password <password> \
  --pipeline-name bike-sharing-pipeline \
  --experiment-name rf-bike-training
```

---

## Model Serving

After the deploy step merges, ArgoCD syncs the KServe `InferenceService` to the cluster.

**V2 inference endpoint:**

```bash
curl -H "Content-Type: application/json" \
  -d @resources/data/test_schema_short.json \
  "http://rf-model-predictor-predictor.kubeflow-user-example-com.svc.cluster.local/v2/models/mlflow-v2-bsd/infer"
```

**Demo interfaces (local):**

```bash
# Flask REST API
python3 mlops_demo/bike_model_api/app.py
# → POST http://localhost:5005/predict

# Streamlit UI
streamlit run mlops_demo/bike_model_app/app.py
```

---

## Further Reading

Detailed infrastructure setup (Kind, Kubeflow, MinIO, MLflow, Gitea, ArgoCD) is in [docs/](docs/).

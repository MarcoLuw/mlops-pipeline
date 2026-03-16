from kfp import dsl
from kfp.dsl import Input, Output, Dataset, component


@component(
    base_image="python:3.9",
    packages_to_install=["kubernetes", "kserve", "mlflow", "python-gitlab==5.6.0"],
)
def deploy_model_kserve(
    mlflow_experiment_data: Input[Dataset],
    mlflow_model_deployment: Input[Dataset],
    kserve_namespace: str,
    service_name: str,
    sa: str,
    gitlab_url: str,
    minio_host: str,
):
    """
    Deploys a model to KServe using GitOps approach.
    Args:
        mlflow_experiment_data (Input[Dataset]): Input dataset containing MLflow experiment data.
        mlflow_model_deployment (Input[Dataset]): Input dataset containing MLflow model deployment data.
        kserve_namespace (str): Namespace for KServe deployment.
        service_name (str): Name of the KServe service.
        sa (str): Service account for KServe deployment.
        gitlab_url (str): GitLab repository URL for GitOps.
    Returns:
        None
    """
    import re
    import time
    import json
    import mlflow
    import yaml
    import gitlab
    from git import Repo
    import os
    from datetime import datetime

    gitlab_token = os.environ["GITLAB_TOKEN"]

    # Get mlflow data
    with open(mlflow_model_deployment.path, "r") as f:
        mlflow_model = json.load(f)

    with open(mlflow_experiment_data.path, "r") as f:
        mlflow_experiment_data = json.load(f)
    if mlflow_experiment_data["mlflow_tracking_uri"]:
        mlflow.set_tracking_uri(mlflow_experiment_data["mlflow_tracking_uri"])
        mlflow.set_experiment(mlflow_experiment_data["experiment_name"])

    mf_model_version = mlflow_model["model_version"]
    mf_model_name = mlflow_model["model_name"]
    mf_client = mlflow.tracking.MlflowClient()
    mf_model_version = mf_client.get_model_version(mf_model_name, mf_model_version)
    mf_model_source = mf_model_version.source
    print(f"-- MLflow Model Source: {mf_model_source} --")

    ## Mlflow tracking server without artifact proxy
    # Azure Storage URL
    # rule = r"wasbs:\/\/(.+)@(.+)\.blob\.core\.windows\.net\/(.+)"
    # container, account, path = re.match(rule, mf_model_source).groups()
    # storage_uri = f"https://{account}.blob.core.windows.net/{container}/{path}"
    # S3 Storage URL
    # rule = r"s3://([^/]+)/(.+)"
    # bucket, path = re.match(rule, mf_model_source).groups()
    # storage_uri = f"{minio_host}/{bucket}/{path}"

    # Mlflow tracking server with artifact proxy (--serve-artifacts)
    # S3 Storage URL
    # rule = r"s3://([^/]+)/(.+)"
    # match = re.match(rule, mf_model_source)

    # if not match:
    #     raise ValueError(f"Invalid S3 URI format: {mf_model_source}")

    # bucket, path = match.groups()
    # storage_uri = f"{minio_host}/{bucket}/{path}"
    storage_uri = mf_model_source
    print(f"-- Storage URI: {storage_uri} --")

    with mlflow.start_run(
        parent_run_id=mlflow_experiment_data["parent_run_id"], run_name="deploy_model_kserve", nested=True
    ) as run:
        run_id = run.info.run_id
        print(f"MLflow Deploy Model Kserve Run ID: {run_id}")

        # Kubernetes
        # kubernetes.config.load_incluster_config()
        # api_instance = client.CustomObjectsApi()
        print(f"-- Storage URL for Model deployment: {storage_uri} --")
        # KServe InferenceService YAML
        isvc = {
            "apiVersion": "serving.kserve.io/v1beta1",
            "kind": "InferenceService",
            "metadata": {
                "name": service_name,
                "namespace": kserve_namespace,
                "labels": {
                    "app.kubernetes.io/part-of": "kubeflow",
                    "model-name": mlflow_model["model_name"],
                    "model-version": mlflow_model["model_version"]
                },
            },
            "spec": {
                "predictor": {
                    "serviceAccountName": sa,
                    "model": {
                        # kubeflow ship with mlserver using python 3.8, it is un-usable because
                        # mlflow log model with base python 3.9, so we have to change this
                        "image": "seldonio/mlserver:1.4.0",
                        "modelFormat": {
                            "name": "mlflow",
                        },
                        # mlflow must be used with protocol version 2
                        "protocolVersion": "v2",
                        "storageUri": storage_uri,
                        "resources": {
                            "requests": {"cpu": "100m", "memory": "1Gi"},
                            "limits": {"cpu": "1", "memory": "2Gi"},
                        },
                    },
                }
            },
        }

        # Define git config and git creds
        # Example format: gitlab_url = "http://10.0.2.4/mlops-practice/mlops-kserve.git"
        gl_pattern = r"https?://([^/]+)/(.+)/(.+)\.git"
        match = re.match(gl_pattern, gitlab_url)
        if match:
            host = match.group(1)
            group_name = match.group(2)
            repo_name = match.group(3)
        else:
            raise ValueError(f"Invalid Gitlab URL format: {gitlab_url}")

        git_username = "kubeflow"  # Since we use gitlab_token for authentication, username can be any name.
        repo_dir = f"/tmp/{repo_name}"
        protocol = "https" if gitlab_url.startswith("https://") else "http"
        auth_repo_url = f"{protocol}://{git_username}:{gitlab_token}@{host}/{group_name}/{repo_name}.git"

        # Get feature branch unique name
        now = datetime.now()
        feature_branch = f"feature/update-inferenceservice-{service_name}-{now.strftime('%Y-%m-%d-%H-%M-%S')}"

        # git clone: gitops repo
        if not os.path.exists(repo_dir):
            try:
                print(f"Git clone: Cloning repository from {gitlab_url}...")
                repo = Repo.clone_from(
                    auth_repo_url,
                    repo_dir,
                    allow_unsafe_protocols=True,
                    allow_unsafe_options=True,
                )
            except Exception as e:
                raise ValueError(f"-- Clone repo {gitlab_url} failed. -- \n{e}")
        else:
            print("Repository already cloned, pulling latest changes...")
            repo = Repo(repo_dir)
            repo.remotes.origin.pull()

        try:
            if feature_branch not in repo.heads:
                repo.create_head(feature_branch)
            repo.git.checkout(feature_branch)
            print(f"Checked out feature branch: {feature_branch}")
        except Exception as e:
            raise ValueError(f"-- Failed to create/checkout feature branch -- \n{e}")

        # Generate temporary manifest
        infer_path = os.path.join(
            repo_dir, "kserve-app/kustomize/base/inferenceservice.yaml"
        )
        if not os.path.exists(infer_path):
            print(f"{infer_path} is not existed!")

        with open(infer_path, "w") as f:
            yaml.dump(isvc, f, default_flow_style=False)
        print(f"Locally Updated '{infer_path}' with the InferenceService template.")
        print("-----------------------------")

        with open(infer_path, "r") as f:
            contents = f.read()
            print("Contents of the file:")
            print(contents)
            print("-----------------------------")
        try:
            # Git repo config
            repo.git.config(
                "user.name", "Kubeflow Pipeline"
            )  # Set a name (e.g., Jenkins CI)
            repo.git.config("user.email", "pipeline@kubeflow.com")  # Set an email
            git_config = repo.git.config("--list")
            print(f"Git Config: {git_config}")
            print("-----------------------------")

            # Git add
            status = repo.git.status()
            print(f"Git status: {status}")
            print("-----------------------------")

            ## Get modified files
            modified_files = [
                item.a_path for item in repo.index.diff(None) if item.change_type == "M"
            ]
            print(
                "Modified files (not staged): ",
                modified_files if modified_files else "None",
            )
            print("-----------------------------")

            repo.git.add(modified_files)
            print("Git add: Added inferenceservice.yaml to staging.")
            print("-----------------------------")

            # Git commit
            if repo.is_dirty():
                commit_message = (
                    "Update inferenceservice.yaml with new InferenceService template"
                )
                repo.git.commit(m=commit_message)
                print(f"Git commit: '{commit_message}'")
                print("-----------------------------")
        except Exception as e:
            raise ValueError(f"Git commit failed: {e}")

        # Git push with credentials
        try:
            remote = repo.remote(name="origin")
            remote_url = auth_repo_url
            remote.set_url(remote_url)  # Set the URL with credentials
            repo.git.push(remote_url)
            print(f"Git push: Changes are pushed to {remote.name}.")
            print("-----------------------------")
        except Exception as e:
            raise ValueError(f"Git push failed")

        # Gitlab construction
        # Gitlab authentication using PAT
        try:
            gl = gitlab.Gitlab(url=f"{protocol}://{host}", private_token=gitlab_token)
            gl.auth()
        except Exception as e:
            raise ValueError(f"GitLab authentication failed!")

        # Get project for creating merge request
        groups = gl.groups.list()
        for g in groups:
            if g.name == group_name:
                group = g
                print(f"--- Group Name: {g.name} ---")
                break

        projects = group.projects.list()
        for p in projects:
            if p.name == repo_name:
                project = gl.projects.get(p.id)
                print(f"--- Project Name: {p.name} ---")
                break

        # Create merge request
        try:
            description = f"""
                        ## Overview
                        Auto-generated MR description.

                        ## Changes
                        - {commit_message}

                        ## How to Test
                        - [ ] Review the code
                        - [ ] Run related tests
            """
            mr = project.mergerequests.create(
                {
                    "source_branch": feature_branch,
                    "target_branch": "main",
                    "title": "Merge request for Inference Service",
                    "description": description,
                }
            )
        except Exception as e:
            print(f"Create merge request failed!!")
            raise (e)
        else:
            print(f"--- Merge Request: --- \nMerge ID: {mr.iid}")

        # Mlflow logging kserve information
        mlflow.log_param("InferenceService", service_name)
        mlflow.log_param("Gitlab URL", gitlab_url)
        mlflow.log_param("storage_uri", storage_uri)
        mlflow.log_param("model_name", mf_model_name)
        mlflow.log_param("model_version", mf_model_version)
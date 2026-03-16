from kfp import dsl
from kfp import kubernetes
from typing_extensions import Optional
from kfp import compiler

from components.env_component.env_preparation import prepare_mlflow_env
from components.data_component.data_preparation import prepare_data
from components.data_component.data_extraction import download_data
from components.train_component.model_training import train_model
from components.evaluate_component.model_evaluation import evaluate_and_save_model
from components.deploy_component.deploy_model_git import deploy_model_kserve


@dsl.pipeline(
    name="bike-sharing-pipeline",
    description="A pipeline to train and deploy a bike-sharing model using MLflow and KServe.",
)
def rf_training_pipeline(
    mlflow_experiment_name: str = "rf-bike-training",
    mlflow_tracking_uri: str = "http://mlflow.mlflow.svc.cluster.local:5000",
    pub_mlflow_tracking_uri: str = "",
    test_size: float = 0.2,
    random_state: int = 42,
    n_estimators: int = 100,
    mlflow_model_name: Optional[str] = "rf-bike-sharing",
    kserve_namespace: str = "kubeflow-user-example-com",
    service_name: str = "rf-model-predictor",
    kserve_sa: str = "kserve-s3-sa",
    gitlab_url: str = "https://gitlab.com",
    minio_host: str = "http://mlflow-minio.mlflow.svc.cluster.local:9000",
    aws_region: str = "ap-southeast-2",
):
    """Kubeflow Pipeline that executes feature engineering, model training, and inference."""


    # pipeline tasks
    prepare_env_task = prepare_mlflow_env(
        mlflow_tracking_uri=mlflow_tracking_uri,
        mlflow_experiment_name=mlflow_experiment_name,
        pub_mlflow_tracking_uri=pub_mlflow_tracking_uri,
    )
    # prepare_env_task.set_caching_options(enable_caching=False)

    download_data_task = download_data(
        mlflow_experiment_data=prepare_env_task.outputs["mlflow_experiment_data"],
        aws_region=aws_region,
    ).after(prepare_env_task)

    prepare_data_task = prepare_data(
        input_data=download_data_task.outputs["output_data"],
        mlflow_experiment_data=prepare_env_task.outputs["mlflow_experiment_data"],
        test_size=test_size,
        random_state=random_state,
    ).after(download_data_task)

    train_task = train_model(
        train_data=prepare_data_task.outputs["output_train_data"],
        mlflow_experiment_data=prepare_env_task.outputs["mlflow_experiment_data"],
        random_state=random_state,
        n_estimators=n_estimators,
    ).after(prepare_data_task)

    # -------------------------------------------------------------------------
    # GPU scheduling (uncomment to enable GPU training)
    #
    # Prerequisites:
    #   1. GPU nodes are tainted with sku=gpu:NoSchedule
    #      (see resources/k8s/node/gpu-node-taint.yaml)
    #   2. The NVIDIA device plugin is installed in the cluster
    #      (see resources/k8s/node/nvidia-device-plugin.yaml)
    #   3. train_model component image must have CUDA-compatible libraries
    #
    # Request 1 GPU for the training step:
    # train_task.set_gpu_limit(1)
    #
    # Target the GPU node pool (label key matches your node's label):
    # train_task.add_node_selector_constraint(
    #     label_name="agentpool",
    #     value="gpu-nodepool",
    # )
    #
    # Tolerate the sku=gpu:NoSchedule taint on GPU nodes so the pod
    # is allowed to be scheduled there:
    # train_task.add_toleration(
    #     kubernetes.V1Toleration(
    #         key="sku",
    #         operator="Equal",
    #         value="gpu",
    #         effect="NoSchedule",
    #     )
    # )
    # -------------------------------------------------------------------------

    evaluate_save_model_task = evaluate_and_save_model(
        mlflow_model_name=mlflow_model_name,
        model=train_task.outputs["output_model"],
        mlflow_experiment_data=prepare_env_task.outputs["mlflow_experiment_data"],
        test_data=prepare_data_task.outputs["output_test_data"],
    ).after(train_task)

    deploy_task = deploy_model_kserve(
        mlflow_experiment_data=prepare_env_task.outputs["mlflow_experiment_data"],
        mlflow_model_deployment=evaluate_save_model_task.outputs[
            "mlflow_model_deployment"
        ],
        kserve_namespace=kserve_namespace,
        service_name=service_name,
        sa=kserve_sa,
        gitlab_url=gitlab_url,
        minio_host=minio_host,
    ).after(evaluate_save_model_task)

    sc_name = "s3-credentials"
    secret_key_to_env = {
        "AWS_ACCESS_KEY_ID": "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY": "AWS_SECRET_ACCESS_KEY",
        "GITLAB_TOKEN": "GITLAB_TOKEN",
        "AWS_REGION": "AWS_REGION",
        # "MLFLOW_TRACKING_USERNAME": "MLFLOW_TRACKING_USERNAME",
        # "MLFLOW_TRACKING_PASSWORD": "MLFLOW_TRACKING_PASSWORD",
    }

    cm_name = "s3-cm"
    config_map_key_to_env = {
        "S3_BUCKET": "S3_BUCKET",
        "S3_DATA_KEY": "S3_DATA_KEY",
    }
    
    tasks = [
        prepare_env_task,
        download_data_task,
        prepare_data_task,
        train_task,
        evaluate_save_model_task,
        deploy_task,
    ]
    for task in tasks:
        kubernetes.use_secret_as_env(
            task=task, secret_name=sc_name, secret_key_to_env=secret_key_to_env
        )
        kubernetes.use_config_map_as_env(
            task=task,
            config_map_name=cm_name,
            config_map_key_to_env=config_map_key_to_env,
        )


# Compile the pipeline
if __name__ == "__main__":
    pipeline_package_path = "inference_artifact/rf_training_pipeline.yaml"
    compiler.Compiler().compile(
        pipeline_func=rf_training_pipeline, package_path=pipeline_package_path
    )

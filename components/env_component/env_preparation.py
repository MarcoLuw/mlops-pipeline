import kfp
from kfp.dsl import component, Output, Dataset


@component(base_image="python:3.9", packages_to_install=["mlflow"])
def prepare_mlflow_env(
    mlflow_experiment_name: str,
    mlflow_experiment_data: Output[Dataset],
    mlflow_tracking_uri: str = "",
    pub_mlflow_tracking_uri: str = "",
):
    import mlflow
    import json

    """
    This function is to prepare MLflow environment for tracking
    Args:
        mlflow_experiment_name (str): MLflow experiment name.
        mlflow_experiment_data (Output[Dataset]): Output dataset to store the MLflow experiment data.
        mlflow_tracking_uri (str): MLflow tracking URI.
        pub_mlflow_tracking_uri (str): Public MLflow tracking URI.
    Returns:
        None
    """

    if mlflow_tracking_uri:
        mlflow.set_tracking_uri(mlflow_tracking_uri)
        mlflow.set_experiment(mlflow_experiment_name)

    with mlflow.start_run() as parent_run:
        parent_run_id = parent_run.info.run_id
        print(f"Parent Run ID: {parent_run_id}")

        with open(mlflow_experiment_data.path, "w") as f:
            json.dump(
                {
                    "parent_run_id": parent_run_id,
                    "experiment_name": mlflow_experiment_name,
                    "mlflow_tracking_uri": mlflow_tracking_uri,
                    "pub_mlflow_tracking_uri": pub_mlflow_tracking_uri,
                },
                f,
            )

        print(f"Completed Parent Run Generation: {mlflow_experiment_data.path}")

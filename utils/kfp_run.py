import json
import argparse
from datetime import datetime
from typing_extensions import Optional

from kfp.client import Client
from common_parser import get_common_parser
from kfp_client_manager import KFPClientManager


def get_pipeline_id(
    client: Client, namespace: str, pipeline_name: str
) -> Optional[str]:
    pipeline_search = client.list_pipelines(
        namespace=namespace,
        filter=json.dumps(
            {
                "predicates": [
                    {
                        "operation": "EQUALS",
                        "key": "display_name",
                        "stringValue": pipeline_name,
                    }
                ]
            }
        ),
    )
    pipeline_id = None
    if pipeline_search.pipelines:
        pipeline_id = pipeline_search.pipelines[0].pipeline_id
    return pipeline_id


def create_pipeline_run(
    client: Client,
    pipeline_name: str,
    namespace: str,
    experiment_name: str,
    run_name: str = None,
    parameters: dict = None,
):
    # Get the pipeline ID from its name
    pipeline_id = get_pipeline_id(
        client=client, namespace=namespace, pipeline_name=pipeline_name
    )
    if not pipeline_id:
        raise ValueError(
            f"Pipeline '{pipeline_name}' not found. Please upload it first."
        )

    # Set default run name if not provided
    if not run_name:
        from datetime import datetime

        now = datetime.now()
        run_name = f"run-{now.strftime('%Y%m%d-%H%M%S')}-{pipeline_name}"

    # Create the run
    try:
        experiment_id = client.get_experiment(
            experiment_name=experiment_name,
            namespace=namespace,
        ).experiment_id
    except ValueError:
        # Create a new experiment if experiment_name does not exist
        print(f'Experiment {experiment_name} does not exist. Creating it first')
        experiment = client.create_experiment(
            name=experiment_name,
            namespace=namespace
        )
        print(f'Creating experiment {experiment_name} successfully')
        print(f'Experiment Info: \n- Experiment Name: {experiment.display_name} \n- Experiment ID: {experiment.experiment_id}')
        experiment_id = experiment.experiment_id

    versions = client.list_pipeline_versions(
        pipeline_id=pipeline_id,
        sort_by="created_at desc",
    )
    last_version_id = versions.pipeline_versions[0].pipeline_version_id
    last_version_name = versions.pipeline_versions[0].display_name
    print(
        f"Last uploaded pipeline version id for pipeline {pipeline_name} ({pipeline_id}) is {last_version_name}({last_version_id})"
    )
    run = client.run_pipeline(
        experiment_id=experiment_id,
        pipeline_id=pipeline_id,
        job_name=run_name,
        version_id=last_version_id,
        enable_caching=False,  # disable cache
        params=parameters or {},  # Use empty dict if no parameters provided
    )
    print(f"Run created with ID: {run.run_id}.")


def main():
    parent_parser = get_common_parser()
    parser = argparse.ArgumentParser(
        description="Create a run for lastest version of pipeline name",
        parents=[parent_parser],
    )
    parser.add_argument(
        "--pipeline-name", type=str, required=True, help="Name of the uploaded pipeline"
    )
    parser.add_argument(
        "--namespace",
        type=str,
        default="kubeflow-user-example-com",
        help="Kubernetes namespace for Kubeflow (default: kubeflow-user-example-com)",
    )
    parser.add_argument(
        "--experiment-name",
        type=str,
        default=None,
        help="Name of the experiment",
    )
    parser.add_argument(
        "--run-name",
        type=str,
        default=None,
        help="Name of the run",
    )
    parser.add_argument(
        "--parameters",
        type=str,
        default=None,
        help='JSON string of pipeline parameters (e.g., \'{"param1": "value1"}\')',
    )

    # Parse arguments
    args = parser.parse_args()
    kcm = KFPClientManager(
        api_url=args.api_url,
        dex_username=args.dex_username,
        dex_password=args.dex_password,
        skip_tls_verify=args.skip_tls_verify,
    )
    client = kcm.create_kfp_client()
    # Convert parameters from JSON string to dict if provided
    parameters = None
    if args.parameters:
        try:
            parameters = json.loads(args.parameters)
            if not isinstance(parameters, dict):
                raise ValueError("Parameters must be a JSON object (dictionary)")
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON for parameters: {e}")

    # Call the function with parsed arguments
    create_pipeline_run(
        client,
        args.pipeline_name,
        args.namespace,
        args.experiment_name,
        args.run_name,
        parameters,
    )


if __name__ == "__main__":
    main()

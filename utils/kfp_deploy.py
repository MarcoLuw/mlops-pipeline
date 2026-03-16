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


def deploy_pipeline(
    client: Client,
    pipeline_path: str,
    pipeline_name: str,
    namespace: str,
):
    now = datetime.now()
    formatted_date = now.strftime("%Y%m%d-%H%M%S")
    description = f"pipeline description for {pipeline_name}"  # FIXME: add description
    pipeline_id = get_pipeline_id(
        client=client, namespace=namespace, pipeline_name=pipeline_name
    )
    if not pipeline_id:
        pipeline = client.upload_pipeline(
            pipeline_path,
            pipeline_name=pipeline_name,
            description=description,
            namespace=namespace,
        )
        print(f"{pipeline_name} created with id {pipeline.pipeline_id}")
    else:
        client.upload_pipeline_version(
            pipeline_path,
            pipeline_version_name=f"v{formatted_date} {pipeline_name}",
            pipeline_id=pipeline_id,
            description=description,
        )
        print(
            f"Uploaded new version of {pipeline_name} with timestamp {formatted_date}"
        )


def main():
    parent_parser = get_common_parser()
    parser = argparse.ArgumentParser(
        description="""Deploy a pipeline to Kubeflow Pipelines.""",
        parents=[parent_parser],
    )
    parser.add_argument(
        "--pipeline-path",
        type=str,
        required=True,
        help="Path to the pipeline YAML file",
    )
    parser.add_argument(
        "--pipeline-name",
        type=str,
        required=True,
        help="Name of the pipeline",
    )
    parser.add_argument(
        "--namespace",
        type=str,
        default="kubeflow-user-example-com",
        help="Kubernetes namespace for Kubeflow",
    )
    args = parser.parse_args()

    kcm = KFPClientManager(
        api_url=args.api_url,
        dex_username=args.dex_username,
        dex_password=args.dex_password,
        skip_tls_verify=args.skip_tls_verify,
    )
    client = kcm.create_kfp_client()
    deploy_pipeline(
        client,
        args.pipeline_path,
        args.pipeline_name,
        args.namespace,
    )


if __name__ == "__main__":
    main()

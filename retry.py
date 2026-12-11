import os, sys
import oci

config = {
    "user": os.environ["OCI_USER"],
    "tenancy": os.environ["OCI_TENANCY"],
    "fingerprint": os.environ["OCI_FINGERPRINT"],
    "key_content": os.environ["OCI_PRIVATE_KEY"],
    "region": "ap-singapore-1",
}
compute = oci.core.ComputeClient(config)
network = oci.core.VirtualNetworkClient(config)
identity = oci.identity.IdentityClient(config)
tenancy = config["tenancy"]

# 防重复:已有 A1 实例就停
instances = compute.list_instances(tenancy).data
for inst in instances:
    if inst.shape == "VM.Standard.A1.Flex" and inst.lifecycle_state not in ("TERMINATED", "TERMINATING"):
        print(f"已有 A1 实例 {inst.display_name} 状态 {inst.lifecycle_state},停止重试")
        sys.exit(0)

ad = identity.list_availability_domains(tenancy).data[0].name

# 找现有 VCN 和公共子网(手动创建失败时可能已建好),没有就新建
vcns = [v for v in network.list_vcns(tenancy).data if v.lifecycle_state == "AVAILABLE"]
if vcns:
    vcn = vcns[0]
else:
    vcn = network.create_vcn(oci.core.models.CreateVcnDetails(
        compartment_id=tenancy, cidr_block="10.0.0.0/16", display_name="vcn-arm")).data
    oci.wait_until(network, network.get_vcn(vcn.id), "lifecycle_state", "AVAILABLE")
    ig = network.create_internet_gateway(oci.core.models.CreateInternetGatewayDetails(
        compartment_id=tenancy, vcn_id=vcn.id, is_enabled=True, display_name="ig-arm")).data
    rt = network.get_route_table(vcn.default_route_table_id).data
    network.update_route_table(rt.id, oci.core.models.UpdateRouteTableDetails(
        route_rules=[oci.core.models.RouteRule(
            destination="0.0.0.0/0", destination_type="CIDR_BLOCK",
            network_entity_id=ig.id)]) )
    print("已新建 VCN 和互联网网关")

subnets = [s for s in network.list_subnets(tenancy, vcn_id=vcn.id).data
           if s.lifecycle_state == "AVAILABLE" and not s.prohibit_public_ip_on_vnic]
if subnets:
    subnet = subnets[0]
else:
    subnet = network.create_subnet(oci.core.models.CreateSubnetDetails(
        compartment_id=tenancy, vcn_id=vcn.id, cidr_block="10.0.0.0/24",
        display_name="subnet-arm-public", availability_domain=ad)).data
    oci.wait_until(network, network.get_subnet(subnet.id), "lifecycle_state", "AVAILABLE")
    print("已新建公共子网")

# Ubuntu 24.04 ARM 镜像
images = compute.list_images(tenancy, operating_system="Canonical Ubuntu",
                             operating_system_version="24.04",
                             shape="VM.Standard.A1.Flex").data
images = [i for i in images if "aarch64" in i.display_name]
if not images:
    print("找不到 Ubuntu 24.04 ARM 镜像")
    sys.exit(1)
image = sorted(images, key=lambda i: i.time_created, reverse=True)[0]

details = oci.core.models.LaunchInstanceDetails(
    compartment_id=tenancy,
    availability_domain=ad,
    shape="VM.Standard.A1.Flex",
    shape_config=oci.core.models.LaunchInstanceShapeConfigDetails(ocpus=2, memory_in_gbs=12),
    display_name="arm-free",
    source_details=oci.core.models.InstanceSourceViaImageDetails(
        image_id=image.id, boot_volume_size_in_gbs=100),
    create_vnic_details=oci.core.models.CreateVnicDetails(
        subnet_id=subnet.id, assign_public_ip=True),
    metadata={"ssh_authorized_keys": os.environ["SSH_PUBLIC_KEY"]},
)
try:
    inst = compute.launch_instance(details).data
    print(f"创建成功!实例 {inst.display_name} 状态 {inst.lifecycle_state}")
except oci.exceptions.ServiceError as e:
    msg = (e.message or "") + (e.code or "")
    if "capacity" in msg.lower() or e.status == 429:
        print(f"容量不足或限流,下次重试:{e.code} {e.message}", flush=True)
        sys.exit(2)
    print(f"创建失败(非容量问题):{e.status} {e.code} {e.message}")
    sys.exit(1)

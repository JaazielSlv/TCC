# frozen_string_literal: true

Vagrant.configure("2") do |config|
  config.vm.box = "bento/ubuntu-22.04"
  config.vm.synced_folder ".", "/vagrant"

  # Topologia:
  # Rede externa (192.168.56.0/24): cliente_externo e roteador (WAN)
  # Rede interna (192.168.57.0/24): roteador (LAN), servidor e monitor
  # Rede de monitoramento (192.168.58.0/24): porta espelhada do roteador
  vm_specs = {
    "cliente_externo" => {
      hostname: "cliente-externo",
      ram: 1024,
      cpus: 1,
      nics: [{ ip: "192.168.56.11", netmask: "255.255.255.0" }]
    },
    "roteador" => {
      hostname: "roteador",
      ram: 6144,
      cpus: 1,
      nics: [
        { ip: "192.168.56.254", netmask: "255.255.255.0" },
        { ip: "192.168.57.254", netmask: "255.255.255.0" },
        { ip: "192.168.58.254", netmask: "255.255.255.0" }
      ]
    },
    "monitor" => {
      hostname: "monitor",
      ram: 1024,
      cpus: 1,
      nics: [
        { ip: "192.168.57.12", netmask: "255.255.255.0" },
        { ip: "192.168.58.12", netmask: "255.255.255.0" }
      ]
    },
    "servidor" => {
      hostname: "servidor",
      ram: 1024,
      cpus: 1,
      nics: [{ ip: "192.168.57.20", netmask: "255.255.255.0" }]
    }
  }

  vm_specs.each do |name, spec|
    config.vm.define name do |vm|
      vm.vm.hostname = spec[:hostname]

      spec[:nics].each do |nic|
        vm.vm.network "private_network", ip: nic[:ip], netmask: nic[:netmask]
      end

      vm.vm.provider "virtualbox" do |vb|
        vb.name = "tcc-#{name}"
        vb.memory = spec[:ram]
        vb.cpus = spec[:cpus]

        # Habilita modo promíscuo em todos os adaptadores host-only (nic2+)
        # Necessário para o roteador espelhar tráfego via tc mirred sem o VirtualBox filtrar MACs
        (2..5).each do |nic_num|
          vb.customize ["modifyvm", :id, "--nicpromisc#{nic_num}", "allow-all"]
        end
      end

      vm.vm.boot_timeout = 0
    end
  end

  # Instala Ansible diretamente dos repositórios nativos do Ubuntu 22.04,
  # evitando o erro de conexão interrompida do PPA Launchpad (IncompleteRead).
  config.vm.provision "shell", inline: "which ansible-playbook >/dev/null 2>&1 || (apt-get update -y && apt-get install -y ansible)"

  config.vm.provision "ansible_local" do |ansible|
    ansible.install = false
    ansible.playbook = "ansible/playbook.yml"
    ansible.compatibility_mode = "2.0"

    ansible.extra_vars = {
      ext_net_cidr: "192.168.56.0/24",
      int_net_cidr: "192.168.57.0/24",
      router_wan_ip: "192.168.56.254",
      router_lan_ip: "192.168.57.254",
      router_wan_interface: "eth1",
      router_lan_interface: "eth2",
      router_mirror_interface: "eth3",
      monitor_interface: "eth2"
    }
  end
end

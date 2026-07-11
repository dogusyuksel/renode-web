SHELL := /bin/bash

.PHONY: setup-vcan run-in-docker run-in-wsl update-mcu-list

setup-vcan:
	@echo "Setting up vcan..."
	@if ip link show dev can0 &> /dev/null; then \
		echo "CAN0 already configured"; \
	else \
		sudo ip link add dev can0 type vcan && \
		sudo ip link set up can0 && \
		sudo ifconfig can0 up; \
	fi
	@if ip link show dev can1 &> /dev/null; then \
		echo "CAN1 already configured"; \
	else \
		sudo ip link add dev can1 type vcan && \
		sudo ip link set up can1 && \
		sudo ifconfig can1 up; \
	fi

run-in-docker: setup-vcan
	bash -c 'sudo git clean -fdX && find scripts -type f \( -name "*.sh" -o -name "makefile" -o -name "Makefile" -o -name "*.py" \) -exec dos2unix {} + && cd scripts && ./docker_ctl.sh -b -s -c "cd /workspace/scripts && ./setup_env.sh && cd /workspace/web && python3 app.py"'

run-in-wsl: setup-vcan
	bash -c 'sudo git clean -fdX && find scripts -type f \( -name "*.sh" -o -name "makefile" -o -name "Makefile" -o -name "*.py" \) -exec dos2unix {} + && sudo ln -sf "$$PWD" /workspace && cd /workspace/scripts && ./setup_env.sh && cd /workspace/web && sudo python3 app.py'

update-mcu-list-in-wsl:
	bash -c 'cd scripts && python3 mcu_data_generator.py'

update-mcu-list-in-docker:
	bash -c 'cd scripts && ./docker_ctl.sh -b -s -c "cd /workspace/scripts && python3 mcu_data_generator.py"'
